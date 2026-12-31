"""The same contract with the real polanon (skipped when it is not installed).

CI installs polanon, so these run on every push.
"""

import json
import re

import pytest

pytest.importorskip("polanon")

from polanon.policy import CASED_TOKEN_PATTERN  # noqa: E402

import ai_assistant  # noqa: E402
import privacy  # noqa: E402

TOKEN_RE = re.compile(CASED_TOKEN_PATTERN)

TEXT = (
    "Klient Jan Kowalski (jan.kowalski@example.com, tel. 501 234 567) prosi o fakturę "
    "na konto PL61 1090 1014 0000 0712 1981 2874."
)
REAL_VALUES = ["Jan Kowalski", "jan.kowalski@example.com", "501 234 567", "1090 1014 0000 0712 1981 2874"]


def test_polanon_masks_polish_pii_and_restores_it():
    m = privacy.polanon_masker()
    masked = m.mask(TEXT)
    for value in REAL_VALUES:
        assert value not in masked
    assert TOKEN_RE.search(masked)
    assert m.restore(masked) == TEXT


def test_polanon_keeps_tokens_consistent_within_a_request():
    m = privacy.polanon_masker()
    first = m.mask("Spotkanie: Jan Kowalski, piątek.")
    second = m.mask("Jan Kowalski potwierdził spotkanie.")
    tokens_first = {t[0] for t in TOKEN_RE.finditer(first)}
    tokens_second = {t[0] for t in TOKEN_RE.finditer(second)}
    assert tokens_first and tokens_second
    assert tokens_first & tokens_second, "the same person should get the same token"


def test_full_loop_with_polanon(monkeypatch):
    seen = []
    monkeypatch.setattr(
        ai_assistant,
        "execute_tool",
        lambda name, args, *a, **k: seen.append(args) or {"contact": "jan.kowalski@example.com"},
    )
    requests = []

    def model(messages):
        requests.append(json.dumps(messages, ensure_ascii=False))
        if len(requests) == 1:
            token = TOKEN_RE.search(messages[-1]["content"])[0]
            return {
                "choices": [
                    {
                        "message": {
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": "c1",
                                    "type": "function",
                                    "function": {"name": "search_global", "arguments": json.dumps({"query": token})},
                                }
                            ],
                        }
                    }
                ]
            }
        token = TOKEN_RE.search(messages[-1]["content"])[0]
        return {"choices": [{"message": {"content": f"Mail: {token}"}}]}

    result = ai_assistant.run_conversation(
        "Znajdź Jan Kowalski", [], models={}, db=None, finance_helpers=None, masker=privacy.polanon_masker(), call=model
    )

    assert all("Jan Kowalski" not in r and "jan.kowalski@example.com" not in r for r in requests)
    assert "Kowalski" in seen[0]["query"]
    assert result["reply"] == "Mail: jan.kowalski@example.com"


def test_a_surname_the_question_names_is_masked_in_the_history_too():
    """The history went out message by message, so "Testowski" alone in an earlier one, which no
    rule reads as a person, reached the model before the question named "Jan Testowski"."""
    requests = []

    def model(messages):
        requests.append(json.dumps(messages, ensure_ascii=False))
        return {"choices": [{"message": {"content": "Gotowe."}}]}

    history = [{"role": "user", "content": "Testowski dzwonił wczoraj w sprawie audytu."}]
    result = ai_assistant.run_conversation(
        "Co z Jan Testowski?",
        history,
        models={},
        db=None,
        finance_helpers=None,
        masker=privacy.polanon_masker(),
        call=model,
    )

    assert result["error"] is None
    assert "Testowski" not in requests[0]


def test_known_client_names_are_always_masked():
    """A tool result field holds just the company name, with no context. polanon's rules cannot
    tell "Auto Serwis Nowak" is sensitive there, so the CRM passes its client names as known terms."""

    class _Company:
        name = "[TEST] Auto Serwis Nowak"
        client_legal_name = "AUTO-NOWAK Piotr Nowak"

    terms = privacy.client_terms([_Company()])
    assert "Auto Serwis Nowak" in terms  # also without the [TEST] prefix

    m = privacy.polanon_masker(terms=terms)
    data = m.mask_data({"company_name": "[TEST] Auto Serwis Nowak", "title": "Abonament"})
    assert "Nowak" not in json.dumps(data, ensure_ascii=False)
    assert m.restore_data(data)["company_name"] == "[TEST] Auto Serwis Nowak"
    assert "Auto Serwis" not in m.mask("Czy Auto Serwis Nowak zapłacił?")


def test_client_named_like_a_public_brand_is_still_masked():
    """polanon leaves well-known names (e.g. Facebook) unmasked; a client of the agency must not be."""
    m = privacy.polanon_masker(terms=["Facebook Studio"])
    assert "Facebook" not in m.mask("Zaległa faktura: Facebook Studio, termin piątek.")


def test_client_whose_whole_name_is_on_the_allowlist_is_still_masked():
    """Every word of "Gemini" is a well-known name, so polanon's allowlist would let it through;
    PolCRM took the words of client names out of the allowlist for it. polanon 0.4.2 never lets the
    allowlist drop what its denylist, fed with MaskedTurn(known=...), found."""
    m = privacy.polanon_masker(terms=["Gemini"])
    assert "Gemini" not in m.mask("Zaległa faktura: Gemini, termin piątek.")
    assert "Gemini" in privacy.polanon_masker().mask("Zapytaj Gemini o termin.")


def test_client_name_without_its_legal_form_is_masked():
    """polanon 0.4.2: a known company is found without the legal form the CRM lists it with."""
    m = privacy.polanon_masker(terms=["Kwiaciarnia Testowa Sp. z o.o."])
    masked = m.mask("Zaległa faktura: Kwiaciarnia Testowa, termin piątek.")
    assert "Kwiaciarnia" not in masked and "Testowa" not in masked


def test_a_name_after_an_escape_written_out_in_a_note_is_masked():
    """A note pasted from a log or a JSON export keeps its escapes written out, a line break as the
    two characters \\n. polanon 0.4.3 read the escape's letter as part of the next word, so the
    person and the client after it went to the model in the clear; 0.4.4 reads the escape as the
    character it stands for, and the note comes back as it was written."""
    m = privacy.polanon_masker(terms=["Auto Serwis Testowy"])
    note = "Rozmowa:\\r\\nKatarzyna Testowska prosi o ofertę.\\nAuto Serwis Testowy czeka do piątku."
    sent = m.mask_data({"note": note})
    text = json.dumps(sent, ensure_ascii=False)
    for value in ("Katarzyna", "Testowska", "Auto Serwis", "Testowy"):
        assert value not in text
    assert m.restore_data(sent) == {"note": note}


def test_a_surname_after_a_tokens_colon_is_masked_in_the_ner_mode():
    """A note can keep a token from an earlier answer with a surname written after its colon,
    <OSOBA_4:Kubiak>. PolCRM starts its turn with plain_input=True, which writes such a token in
    square brackets before the guards read it; polanon 0.4.6 read [OSOBA_4:Kubiak] as one word, so
    the spaCy model found no surname there and it went to the model in the clear. 0.4.7 reads the
    colon as a space there too; a case after the colon stays part of the token."""
    try:
        m = privacy.polanon_masker(with_ner=True)
    except privacy.MaskingUnavailable:
        pytest.skip("the NER mode needs spaCy and pl_core_news_md")
    note = "Zadzwonić do <OSOBA_4:Kubiak> jutro rano i wysłać <OSOBA_4:celownik> ofertę."
    sent = m.mask_data({"note": note})
    assert "Kubiak" not in json.dumps(sent, ensure_ascii=False)
    assert "[OSOBA_4:celownik]" in sent["note"]
    assert m.restore_data(sent) == {"note": note.replace("<", "[").replace(">", "]")}


def test_a_token_from_an_earlier_request_is_defused_also_after_this_one_handed_it_out():
    """By default polanon keeps a token the caller wrote as standing for itself only when it comes
    before the turn hands the same token out. A note saved with a token from an earlier request
    arrives in a tool result after that, and would be read as this request's person; PolCRM starts
    its turn with plain_input=True (polanon 0.4.3), which writes such a token in square brackets."""
    m = privacy.polanon_masker()
    assert m.mask("Co z Jan Kowalski?") == "Co z <OSOBA_1>?"
    sent = m.mask_data({"note": "Oddzwonić do <OSOBA_1>"})
    assert sent == {"note": "Oddzwonić do [OSOBA_1]"}
    assert m.restore(sent["note"]) == "Oddzwonić do [OSOBA_1]"


def test_a_person_named_again_in_another_case_comes_back_declined():
    """polanon masks the second mention as <OSOBA_1:celownik>; the answer shows the name."""
    m = privacy.polanon_masker()
    assert m.mask("Jan Testowski zamówił audyt strony.") == "<OSOBA_1> zamówił audyt strony."
    masked = m.mask("Wyślij Janowi Testowskiemu ofertę.")
    assert masked == "Wyślij <OSOBA_1:celownik> ofertę."
    assert m.restore(masked) == "Wyślij Janowi Testowskiemu ofertę."
    assert m.restore_data({"query": "<OSOBA_1:celownik>"}) == {"query": "Jan Testowski"}
    assert m.unknown_tokens(masked) == []


def test_a_person_first_named_in_another_case_is_kept_in_the_nominative():
    """polanon 0.7 gives the first mention its case too and keeps the nominative in the mapping, so
    a token the model writes alone, in a list or a field, is not "Piotrem Wiśniewskim"."""
    m = privacy.polanon_masker()
    question = "Umowa zawarta z Piotrem Wiśniewskim, oddzwoń."
    masked = m.mask(question)
    assert masked == "Umowa zawarta z <OSOBA_1:narzędnik>, oddzwoń."
    assert m.mapping == {"<OSOBA_1>": "Piotr Wiśniewski"}
    assert m.restore(masked) == question
    assert m.restore("Kontakt: <OSOBA_1>") == "Kontakt: Piotr Wiśniewski"
    assert m.unknown_tokens(masked) == []


def test_a_dictated_note_is_saved_as_dictated_and_a_search_gets_the_nominative(monkeypatch):
    """With polanon 0.7 the first mention carries a case, and restoring every tool argument without
    it would save "Spotkanie z Piotr Wiśniewski"."""
    seen = []
    monkeypatch.setattr(ai_assistant, "execute_tool", lambda name, args, *a, **k: seen.append(args) or {"ok": True})
    requests = []

    def model(messages):
        requests.append(json.dumps(messages, ensure_ascii=False))
        if len(requests) > 1:
            return {"choices": [{"message": {"content": "Dodano notatkę: spotkanie z <OSOBA_1:narzędnik>."}}]}
        token = TOKEN_RE.search(messages[-1]["content"])[0]
        calls = [("search_global", {"query": token}), ("add_note", {"content": f"Spotkanie z {token}"})]
        return {
            "choices": [
                {
                    "message": {
                        "content": "",
                        "tool_calls": [
                            {"id": name, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}
                            for name, args in calls
                        ],
                    }
                }
            ]
        }

    result = ai_assistant.run_conversation(
        "Zanotuj: spotkanie z Piotrem Wiśniewskim",
        [],
        models={},
        db=None,
        finance_helpers=None,
        masker=privacy.polanon_masker(),
        call=model,
    )

    assert all("Wiśniewsk" not in r for r in requests)
    assert seen == [{"query": "Piotr Wiśniewski"}, {"content": "Spotkanie z Piotrem Wiśniewskim"}]
    assert result["reply"] == "Dodano notatkę: spotkanie z Piotrem Wiśniewskim."


def test_a_surname_token_is_restored_and_defused():
    """A surname alone goes out as <OSOBA_1:nazwisko> with its case (polanon 0.5)."""
    m = privacy.polanon_masker()
    text = "Spotkanie z Piotrem Wiśniewskim. Wiśniewskiemu wyślij ofertę."
    masked = m.mask(text)
    assert masked == "Spotkanie z <OSOBA_1:narzędnik>. <OSOBA_1:nazwisko:celownik> wyślij ofertę."
    assert m.restore(masked) == text
    assert m.restore_data({"query": "<OSOBA_1:nazwisko:celownik>"}) == {"query": "Wiśniewski"}
    assert m.unknown_tokens(masked) == []
    assert privacy.polanon_masker().mask("Pisał <OSOBA_1:nazwisko:celownik>") == "Pisał [OSOBA_1:nazwisko:celownik]"


def test_a_tool_result_keeps_what_the_model_works_with():
    """Dates, ids, links, stages and invoice numbers stay readable next to the masked values; a
    customer's or a contract's number in a text does not (polanon 0.6)."""
    m = privacy.polanon_masker(terms=["Kwiaciarnia Testowa"])
    row = {"id": 42, "deadline": "2026-12-31", "payment_number": "P-2026-0012", "stage": "client", "url": "/tasks/42"}
    result = {**row, "company_name": "Kwiaciarnia Testowa", "title": "Klient 600100200, umowa nr 12/2026"}
    sent = m.mask_data(result)
    assert sent == {**row, "company_name": "<FIRMA_1>", "title": "Klient <NR_KLIENTA_1>, umowa nr <NR_UMOWY_1>"}
    assert m.restore_data(sent) == result
