"""Optional PII masking for the AI assistant, powered by polanon (in ``requirements.txt``).

Before anything is sent to OpenRouter, personal data in the conversation (names, e-mails, phone
numbers, NIP/PESEL, IBANs, company names...) is replaced with tokens such as ``<OSOBA_1>`` or
``<EMAIL_1>``. The model only ever sees the tokens. The mapping token -> real value lives in memory
for the duration of one request and is used to:

* restore real values in the arguments of tool calls before a tool touches the database
  (the model may call ``get_company(name="<FIRMA_1>")``),
* restore real values in the final answer shown to the user.

The masking itself is polanon's :class:`~polanon.MaskedTurn`, one per request: it keeps the mapping,
masks client names the CRM knows (``known=``), writes a token already in the input as ``[OSOBA_1]``
(``plain_input=True``) and restores. A person named in another case than the nominative goes out as
``<OSOBA_1:celownik>``, since polanon 0.7 also at the first mention, and the mapping keeps the
nominative. In the answer, and in the text a tool saves, such a token comes back declined ("Janowi
Kowalskiemu"); in a tool's search phrase it comes back as the mapping holds it ("Jan Kowalski").

Rules (the same as in PolCV, https://github.com/boromat/polcv):

* without polanon installed and with masking switched off, the assistant works exactly as before,
* when masking is switched ON but polanon is missing or fails, NOTHING is sent to the model
  (:class:`MaskingUnavailable` is raised) - better an error than personal data sent in clear text.

This module imports nothing from Flask or the database, so it can be unit tested in isolation.
"""

from __future__ import annotations

import importlib.util
from typing import TYPE_CHECKING, Any, Callable

if TYPE_CHECKING:  # polanon is imported lazily, see polanon_masker
    from polanon import MaskedTurn

import i18n
from i18n import _

#: Appended to the system prompt when masking is on, so the model treats tokens as real values.
TOKENS_NOTE = (
    "\n\nDANE OSOBOWE SA ZAMASKOWANE: imiona i nazwiska, e-maile, telefony, NIP, numery kont i nazwy "
    "firm w rozmowie i w wynikach narzedzi sa zastapione tokenami w nawiasach ostrych, np. <OSOBA_1>, "
    "<EMAIL_1>, <FIRMA_1>. Traktuj token jak prawdziwa wartosc. Gdy przekazujesz ja do narzedzia "
    "albo cytujesz w odpowiedzi, przepisz token dokladnie tak, jak jest zapisany - bez odmiany, bez "
    "zmiany liter i bez spacji w srodku. Token osoby moze miec po dwukropku przypadek: <OSOBA_1:celownik> "
    "to ta sama osoba co <OSOBA_1>. Tam, gdzie osoba stoi sama (argument query, pole, lista, podpis), pisz "
    "token bez przypadka. Token z dopiskiem :nazwisko to samo nazwisko tej osoby. Nie tworz nowych tokenow."
)
#: The same note for the English system prompt (see :func:`tokens_note`).
TOKENS_NOTE_EN = (
    "\n\nPERSONAL DATA IS MASKED: first and last names, e-mails, phone numbers, tax IDs (NIP), account "
    "numbers and company names in the conversation and in tool results are replaced with tokens in angle "
    "brackets, e.g. <OSOBA_1>, <EMAIL_1>, <FIRMA_1>. Treat a token as the real value. When you pass it to a "
    "tool or quote it in your answer, copy the token exactly as it is written - do not change its letters "
    "and do not add spaces inside. A person's token may carry a Polish grammatical case after a colon: "
    "<OSOBA_1:celownik> is the same person as <OSOBA_1>. In an English sentence, and where the person stands "
    "alone (the query argument, a field, a list, a signature), write the token without the case. A token "
    "with :nazwisko stands for that person's surname alone. Do not create new tokens."
)


def tokens_note(lang: str | None = None) -> str:
    """TOKENS_NOTE in the language of the current request (the assistant answers in that language)."""
    return TOKENS_NOTE_EN if (lang or i18n.current_language()) == "en" else TOKENS_NOTE


#: Tool arguments compared with what the records hold (list_companies, search_global). Every other
#: string a tool takes is text it saves, such as a note's content or a task's title.
SEARCH_ARGUMENTS = frozenset({"query"})


class MaskingUnavailable(RuntimeError):
    """Masking is switched on but cannot run. The caller must not contact the model."""


def client_terms(companies) -> list[str]:
    """Known client names to mask always: trade name, legal name and the name without a "[TAG] " prefix."""
    out: list[str] = []
    for c in companies:
        for value in (getattr(c, "name", ""), getattr(c, "client_legal_name", "")):
            value = (value or "").strip()
            if not value:
                continue
            out.append(value)
            if value.startswith("[") and "] " in value:
                out.append(value.split("] ", 1)[1])
    return out


def polanon_status() -> dict[str, Any]:
    """What the settings page shows: is polanon installed, which version, is spaCy NER available."""
    info: dict[str, Any] = {"installed": False, "version": None, "ner": False}
    if importlib.util.find_spec("polanon") is None:
        return info
    try:
        import polanon  # noqa: PLC0415 - optional dependency, imported lazily on purpose

        info["installed"] = True
        info["version"] = getattr(polanon, "__version__", None)
    except Exception:  # broken install - report as missing rather than crash the settings page
        return info
    info["ner"] = (
        importlib.util.find_spec("spacy") is not None and importlib.util.find_spec("pl_core_news_md") is not None
    )
    return info


# One anonymizer per (with_ner) flag for the whole process: building the guards (and loading the
# spaCy model) is the expensive part, and polanon's Anonymizer keeps no per-call state.
_ANONYMIZERS: dict[bool, Any] = {}


def _get_anonymizer(with_ner: bool):
    if with_ner not in _ANONYMIZERS:
        try:
            from polanon import WELL_KNOWN_NAMES, Allowlist, Anonymizer, default_guards  # noqa: PLC0415
        except ImportError as exc:
            raise MaskingUnavailable(_("pakiet polanon nie jest zainstalowany (pip install polanon)")) from exc
        try:
            guards = default_guards(with_ner=with_ner)
        except ModuleNotFoundError as exc:  # spaCy or the Polish model missing
            raise MaskingUnavailable(str(exc)) from exc
        _ANONYMIZERS[with_ner] = Anonymizer(guards, allowlist=Allowlist(WELL_KNOWN_NAMES))
    return _ANONYMIZERS[with_ner]


def _fail_closed(mask: Callable[[Any], Any], value: Any) -> Any:
    """Run one of polanon's masks; any failure becomes :class:`MaskingUnavailable` (fail closed).

    polanon's own ``MaskingUnavailableError`` names the failure and never quotes the text.
    """
    try:
        return mask(value)
    except Exception as exc:
        raise MaskingUnavailable(_("blad polanon: %(error)s", error=exc)) from exc


class Masker:
    """Masks one assistant request with polanon's :class:`~polanon.MaskedTurn`.

    The turn keeps one mapping for the whole request, so a value gets one token in the history, the
    question and every tool result. :func:`polanon_masker` starts it with ``plain_input=True``:
    numbering starts again in every request, while the history, a note in the database or what the
    user types may hold a token from an earlier one, so token-shaped text in the input is written
    as ``[OSOBA_1]`` and never restored to whoever gets ``<OSOBA_1>`` this time. Around the turn
    PolCRM adds what it leaves to the caller: any failure is :class:`MaskingUnavailable` with a
    message in the interface language, a text that is empty or not a string passes as it is, a
    date or a ``Decimal`` in a tool result is masked as the text it is sent as, and a search phrase
    in tool arguments comes back without the case.
    """

    def __init__(self, turn: MaskedTurn) -> None:
        self.turn = turn

    @property
    def mapping(self) -> dict[str, str]:
        """A copy of the request's token -> real value mapping."""
        return self.turn.mapping

    # ── outgoing: real -> tokens ───────────────────────────────

    def mask(self, text: str) -> str:
        """Mask one text."""
        if not text or not isinstance(text, str):
            return text
        return _fail_closed(self.turn.mask, text)

    def mask_messages(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Mask chat messages (``role``, ``content``) together.

        A value polanon recognises in a later message is masked in the earlier ones too: the history
        says "Testowski dzwonił", a surname no rule reads alone, and the question names "Jan Testowski".
        """
        return _fail_closed(self.turn.mask_messages, messages)

    def mask_data(self, value: Any) -> Any:
        """Mask every string inside a JSON-like value (tool results). Keys and numbers stay as they are.

        A value polanon recognises in one string is masked in the others too, also in one before it.
        Anything else becomes its ``str`` first (a date, a ``Decimal``), as ``json.dumps(default=str)``
        sends it, so it is masked too and not sent as text after the masking.
        """
        return _fail_closed(lambda v: self.turn.mask_data(v, default=str), value)

    # ── incoming: tokens -> real ───────────────────────────────

    def restore(self, text: str) -> str:
        """Replace known tokens in the answer with real values; unknown ones stay.

        A token with a case gives the name declined, ``<OSOBA_1:celownik>`` "Janowi Kowalskiemu";
        a name polanon cannot decline for sure comes back as written.
        """
        if not text or not isinstance(text, str):
            return text
        return self.turn.restore(text)

    def restore_data(self, value: Any) -> Any:
        """Restore tokens inside a JSON-like value (tool call arguments).

        A search phrase (:data:`SEARCH_ARGUMENTS`) is looked up in the database, so a token with a
        case gives the name as the mapping holds it, ``<OSOBA_1:narzędnik>`` "Jan Kowalski". Any
        other text is saved for people to read, so the name is declined as in the answer: "Spotkanie
        z <OSOBA_1:narzędnik>" is saved as "Spotkanie z Janem Kowalskim".
        """
        if not isinstance(value, dict):
            return self.turn.restore_data(value)
        return {k: self.turn.restore_data(v, as_held=k in SEARCH_ARGUMENTS) for k, v in value.items()}

    def unknown_tokens(self, text: str) -> list[str]:
        """Tokens in a model answer the request never handed out, each without its case, sorted."""
        return self.turn.unknown_tokens(text or "")


def ensure_available(with_ner: bool = False) -> None:
    """Raise :class:`MaskingUnavailable` when polanon (or spaCy for NER) cannot run."""
    _get_anonymizer(with_ner)


def polanon_masker(with_ner: bool = False, terms=()) -> Masker:
    """A :class:`Masker` on a turn of polanon's anonymizer. Raises :class:`MaskingUnavailable` when it cannot run.

    ``terms`` are values the CRM already knows are sensitive (client company names). polanon's
    rules find names with a legal form ("sp. z o.o.") or a first name, but not "Auto Serwis Nowak".
    The turn masks known terms always, as ``<FIRMA_n>``: also without the legal form a term is
    listed with, when two words or more are left, and also when polanon's allowlist of public names
    holds them, since a client of the agency is never "just public". The turn reuses the cached
    guards, so the spaCy model is not loaded again. ``plain_input=True``: PolCRM keeps the history
    with real values and starts a turn per request (see :class:`Masker`).
    """
    anonymizer = _get_anonymizer(with_ner)
    known = [t for t in dict.fromkeys(t.strip() for t in terms if t) if len(t) >= 3]
    return Masker(_fail_closed(lambda values: anonymizer.turn(known=values, plain_input=True), known))
