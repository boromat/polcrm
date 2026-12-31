# Changelog

## 1.3.0 - 2026-12-31

With masking on, the assistant sends less to the model, and a name keeps its grammatical case in
what it writes: contract and customer numbers go out as tokens, and a dictated "spotkanie z Piotrem
Wiśniewskim" is saved in those words. With masking off nothing changes, and there is nothing to
convert after the upgrade.

### Changed

- **polanon 0.7.1**, from 0.4.7. With masking on, more is replaced before anything goes to the
  model: contract, customer and document numbers ("umowa nr 12/2026" goes out as
  `umowa nr <NR_UMOWY_1>`), API keys named in words, and phone numbers as North America groups them.
  Some values get another type, so another token: "Klient 600100200" is `<NR_KLIENTA_1>`, before
  `<TELEFON_1>`. Order numbers after their word, 127.0.0.1 and addresses set aside for manuals are
  sent as written, and so are a few other numbers that are nobody's. All of polanon's changes are in
  its [CHANGELOG](https://github.com/boromat/polanon/blob/main/CHANGELOG.md).
  0.7.1 adds one fix to 0.7.0, in `mask_known_values`, which PolCRM does not call: it masks the
  history anew with every question. `requirements.txt` pins polanon 0.7.1; where the NER mode is on,
  install `polanon[ner]==0.7.1`.
- **A person first named in another case comes back in the nominative where the name stands alone.**
  After "umowa z Piotrem Wiśniewskim" the model gets `<OSOBA_1:narzędnik>`, and a bare `<OSOBA_1>`
  in its answer is "Piotr Wiśniewski", before "Piotrem Wiśniewskim"; a name polanon cannot decline
  for sure is kept as written. The assistant also searches for the nominative, so it finds a record
  kept as "Piotr Wiśniewski"; a note that has the name only in another case is not found by it. The
  note in the system prompt tells the model what the case after the colon means and when to leave it
  out.
- Nothing has to be converted or indexed again: the mapping lives for one request, and the database
  holds real values, never tokens.

### Fixed

- **A name in a note or a task the assistant saves keeps its case.** Tool arguments were restored
  without the case of a token, which fits a search but not a text: "Spotkanie z
  `<OSOBA_1:narzędnik>`" was saved as "Spotkanie z Piotr Wiśniewski". It happened when the person had
  been named before, and with polanon 0.7 it would at the first mention too. Now only the search
  phrase (`query`) drops the case; a title, a description and a note's content get the name declined.

## 1.2.3 - 2026-12-07

### Security

- **In the NER mode a surname after a token's colon no longer goes out.** This closes the gap
  1.2.2's CHANGELOG named. A note can keep a token from an earlier answer with a surname written
  after its colon, `<OSOBA_4:Kubiak>`. PolCRM starts each request's turn with `plain_input=True`,
  which writes such text as `[OSOBA_4:Kubiak]` before the guards read it, and polanon 0.4.6 read
  that as one word, so the spaCy model found no surname there and "Kubiak" reached the model in
  the clear on every request. polanon 0.4.7 reads the colon there as a space: the surname is
  masked, `[OSOBA_4:<OSOBA_1>]`, and comes back as `[OSOBA_4:Kubiak]`, while a case after the
  colon, `[OSOBA_4:celownik]`, stays as written. Of polanon's 45 made-up sentences with a name
  after a token's colon, 0 were masked through such a turn and 39 are now; what the spaCy model
  does not read as a name still goes out, as anywhere else in the text. The rules-only mode, which
  finds a person by a first name, masked such a lone surname neither before nor now.
  `requirements.txt` pins polanon 0.4.7.

### Changed

- **polanon 0.4.7.** Only a token written in the text with a word after its colon reads
  differently; everything else is masked as with 0.4.6, and the arbiter stays off.

## 1.2.2 - 2026-12-07

### Security

- **A name after an escape written out in a note no longer goes out.** A note or an e-mail pasted
  from a log or a JSON export keeps its escapes as two characters, a line break as `\n`, "ś" as
  `\u015b`. polanon 0.4.3 read the escape's letter as part of the next word, so with masking on,
  `Rozmowa:\r\nKatarzyna Testowska` in a tool result reached the model with the whole name in the
  clear, and so did a client the CRM knows right after such an escape (`\nAuto Serwis Testowy`).
  In the NER mode the first name still went out. polanon 0.4.4 reads `\n`, `\r`, `\t`, `\"`, `\/`
  and `\uXXXX` as the characters they stand for, so the name is masked, and the note comes back as
  it was written. `requirements.txt` pins polanon 0.4.6.

### Fixed

- **In the NER mode a note with escapes written out is masked no wider than its names.** polanon
  0.4.3 took the words around such an escape into the name: `Kontakt:\nNowak Serwis` became one
  company and `Jan Nowak.\nUwagi:\nbrak\nTermin` one person, so the model saw less of the note
  than it was given. polanon 0.4.4 masks "Nowak Serwis" and "Jan Nowak" alone.

### Changed

- **polanon 0.4.6.** In the NER mode a history sent again with the next question is masked faster:
  polanon's ML filter now remembers the texts it reviewed, and PolCRM keeps one anonymizer per
  process. On a made-up history of 60 messages the next requests took about 0.1 s instead of 0.14 s.
  The arbiter added in 0.4.5 (CLARIN-PL's FastPDN beside the spaCy model) is off by default and
  PolCRM does not turn it on, so 0.4.6's fixes to it change nothing here. 0.4.6 also masks a
  surname written after a token's colon (`<OSOBA_4:Kubiak>`), but not yet in PolCRM: the turn
  starts with `plain_input=True`, which writes such text as `[OSOBA_4:Kubiak]` before the guards
  read it, so the surname after the colon goes out as it did with 0.4.3.

## 1.2.1 - 2026-11-22

### Changed

- **The masking runs on polanon's own `MaskedTurn`.** `privacy.Masker` kept its own mapping and
  restore, gave tool arguments the values as masked by cutting the case off each token itself,
  wrote a token already in the input as `[OSOBA_1]` itself, and built a new anonymizer for every
  request with a `DenylistGuard` for the client names and an allowlist without their words.
  polanon 0.4.2 and 0.4.3 do all of that: the turn keeps the mapping, `restore_data(...,
  as_held=True)` gives tool arguments the names as the database holds them, `plain_input=True`
  writes a token from an earlier request in square brackets, and `known=` masks the client names,
  which polanon's allowlist no longer lets through. It also finds a client's name without the legal
  form the CRM lists it with ("Kwiaciarnia Testowa" for "Kwiaciarnia Testowa Sp. z o.o."), and
  masks surnames in more cases ("Lisowi", "Dudzie") and the town after a postcode. A date or an
  amount in a tool result is now masked as the text it is sent as. `requirements.txt` pins polanon
  0.4.3.

### Security

- **A surname in the history no longer goes out when only the question says who it is.** The
  history was masked message by message, before the question, so "Testowski dzwonił wczoraj" in an
  earlier message, a surname no rule reads alone, reached the model in the clear even when the
  question then named "Jan Testowski". The history and the question are now masked together
  (`MaskedTurn.mask_messages`), and a value recognised in a later message is masked in the earlier
  ones too.

## 1.2.0 - 2026-11-20

### Added

- **`OUTPUT_DIR` sets the folder for the app's files.** Uploaded files, contracts, audit reports,
  whiteboard images and CSV exports go to `output/` next to the app unless `OUTPUT_DIR` names
  another folder. The tests point it at their temporary folder, so a test run no longer leaves
  contract PDFs and uploads in `output/`. Leave it unset in Docker, where the volume is mounted at
  `/app/output`, and add the folder to `ReadWritePaths` under systemd.

### Security

- **A failed PageSpeed call no longer writes the API key to the log.** When the connection to
  Google dropped, the audit scoring logged the error as `requests` gave it, and that quotes the
  whole request address with `key=` in it. The key is now masked in that warning, as 1.1.4 did for
  the Google Maps errors.

## 1.1.4 - 2026-11-20

### Security

- **A comment could run a script in the browser of the person it mentioned.** When a form was
  sent, the button showed a spinner by putting its own text back through `innerHTML`. That text
  is already decoded, so in the inbox, where the button holds the snippet of the comment that
  mentions you, a snippet such as `<img src=x onerror=...>`, escaped by the template, became
  markup and ran as whoever clicked it, an administrator included. The button is now rebuilt
  from nodes, its text as text. Found by CodeQL (js/xss-through-dom) and checked in a browser.
- **The Werkzeug debugger needs `FLASK_DEBUG=1`.** Without `FLASK_ENV=production` the app ran the
  Flask server in debug mode, and `FLASK_ENV` defaults to `development`, so a deployment whose
  `.env` left it out showed tracebacks and the debugger through the tunnel. The development server
  now runs without it unless `FLASK_DEBUG=1` is set, which `scripts/start.bat` and the README's
  local commands do. Found by CodeQL (py/flask-debug).
- **The address after login refuses a backslash and an encoded slash.** `next=/\evil.example`
  passed the check, and a browser reads a backslash as a slash; it was safe only because Werkzeug
  happened to encode the backslash in the redirect. The check now refuses a backslash, `/%2f`,
  `/%5c` and control characters itself. Found by CodeQL (py/url-redirection).
- **A failed Google search no longer puts the API key in its error.** When the connection to Google
  dropped, the competitor search in an audit answered with the error text and the lead search
  flashed it. That text quotes the whole request address, `key=` included, and a flash travels in
  the session cookie as well. Both now show Google's own answer (`REQUEST_DENIED` and the like) or
  a plain sentence, and the details go to the server log with the key masked. The search page
  still gives the key to the browser, because the Maps JavaScript API needs it there. Found by
  CodeQL (py/stack-trace-exposure).
- **An uploaded file keeps only a plain extension on disk.** A file is stored under a random name
  and the extension it was sent with, taken from the browser as it was, so `notatka.txt:ukryty`
  wrote into an NTFS stream on Windows and left the stored file itself empty. The extension is
  now kept only when it is a short run of letters and digits, in lower case; the download still
  uses the name the file was sent with. Found by CodeQL (py/path-injection).

## 1.1.3 - 2026-11-19

### Changed

- polanon 0.4.1 comes with `requirements.txt`, so the Docker image can mask personal data before
  an AI call too; it had no way to, and switching masking on there stopped the assistant. polanon
  has no dependencies of its own; the more thorough NER mode still needs `polanon[ner]` and the
  spaCy model.

### Fixed

- With masking on, a token already in the text, one the model made up and the conversation kept
  or one typed by hand, went to the model as it was. Numbering starts again in every request, so
  an old `<OSOBA_1>` could stand next to the person who got `<OSOBA_1>` this time and come back as
  that person's name. Such a token is now defused to `[OSOBA_1]` before masking, as in PolSales.

## 1.1.2 - 2026-11-19

### Fixed

- With masking on, the assistant's answer showed a person named again in another case as the
  token itself, `<OSOBA_1:celownik>`, which polanon 0.4 writes for such a mention and the model
  copies. Its restore read only tokens without a case, so a tool also got the token as an
  argument and the count of unknown tokens missed it. The answer now gets the name declined
  ("Janowi Kowalskiemu") through polanon's own restore, and a tool gets it as written.

### Changed

- polanon, used by the tests and by the optional masking of personal data before an AI call,
  raised to 0.4.1 (from 0.3.6), the version `pip install polanon` installs today. Since 0.3.6 it
  masks a PESEL however its digits are grouped, a name written with Cyrillic letters that look
  Latin and a KRS number as KRS, and a person named again in another case gets a token with the
  case. The test suite passes unchanged.

## 1.1.1 - 2026-11-19

### Changed

- The Docker image runs Python 3.15 (from 3.12), and CI runs the tests on 3.15 next to 3.12 and
  3.13. Every dependency installs from a ready wheel on amd64 and arm64.

## 1.1.0 - 2026-11-18

### Added

- Releases are published from a version tag: a GitHub release with this file's section for the
  version, and a Docker image for amd64 and arm64 at `ghcr.io/boromat/polcrm`, tagged with the
  version, the minor version and `latest`.

### Changed

- polanon, used by the tests and by the optional masking of personal data before an AI call,
  raised to 0.3.6 (from 0.2.2). Its rules read more Polish names and identifiers, a birth date
  under a key such as `birthday` is masked, and English words of software, code and identifiers
  are no longer taken for names. The test suite passes unchanged.

### Fixed

- A project, payment, content post or offer sent without a valid company or package, or with one
  that no longer exists, is answered with 400 instead of a server error. An offer with no active
  package to choose from was one way to get there. A custom price on an offer accepts a decimal
  comma, like the other amounts.

## 1.0.1 - 2026-11-10

### Security

- Dependencies with known vulnerabilities raised to fixed versions: cryptography 50.0.2 (from
  43.0.3, with a patched bundled OpenSSL), Flask 3.1.3, fpdf2 2.8.9, bleach 6.4.0, Markdown 3.8.2,
  requests 2.33.1 and python-dotenv 1.2.4. Rendered and sanitized Markdown is unchanged.

## 1.0.0 - 2026-11-09

First public release. PolCRM comes from an internal tool built for a two-person agency, which was
deployed but never went into daily use. The changes against that version come in two parts:
preparing the code for publication, then what a stand-alone deployment by any small agency needs
(own login, a team of any size, Polish and English, PostgreSQL and Docker).

### Stand-alone deployment

#### Added

- Password login (scrypt hashes, rate limiting per account and IP, fresh session on login, sessions
  bound to the password), first-run `/setup` and `scripts/create_admin.py`. `AUTH_MODE` selects
  `password` (default), `cloudflare` (Cloudflare Access header) or `profile` (local demo only,
  refused in production).
- Team management in Settings → Team: any number of people, roles `admin` / `member`, deactivation,
  password resets; own profile with name, color, language and password change. Admin-only routes
  are enforced on the server; the last administrator cannot be demoted or deactivated.
- English interface: `i18n.py` (Polish source strings as keys, `translations/en/*.json`, Jinja i18n,
  JS `t()`), PL/EN switch in the top bar and on the login page, dates in both languages, English
  PDFs and assistant answers, English default templates with `DEFAULT_LANGUAGE=en`.
  `scripts/i18n_check.py` and tests guard completeness and Polish leftovers in the English UI.
- PostgreSQL support (`psycopg`), `Dockerfile` and `docker-compose.yml` with PostgreSQL 16, CI jobs
  for PostgreSQL and the Docker image.
- Tests for login, roles and team, translations, contracts with PDFs, file uploads, whiteboards,
  audits (edit form, HTML and PDF report in both languages) and deleting a company or a whiteboard
  with everything linked to it. 114 tests, the same suite on SQLite and PostgreSQL 16.
- Demo data: three accounts with passwords, a finished audit with competitors and a whiteboard.
- The PWA manifest is served per language (`/manifest.webmanifest`) instead of a static Polish file.

#### Changed

- `app.py` (almost 4,000 lines) split into `core.py` and `routes/` modules by area; URLs and endpoint
  names are unchanged (route map compared before and after).
- The dashboard team pulse and day timeline work for any team size, with two queries in total
  instead of three per person; demo data has three accounts.
- Fresh installations no longer create the two default profiles; the first account is the
  administrator created in `/setup`, in the language the setup page was shown in. New accounts
  start in `DEFAULT_LANGUAGE`.
- The activity log and task history show labels instead of codes ("Status change", "To do → In
  progress" instead of `status_change`, `todo → in_progress`).
- Google Places requests (lead search, competitors) use `DEFAULT_LANGUAGE` instead of a fixed `pl`.
- Settings sit in one centred column on wide screens; the team table headers line up with their
  columns and select fields have the same height as text fields.

#### Fixed

- Contract and audit PDFs failed with an fpdf "Not enough horizontal space" error whenever two
  text lines followed each other (`multi_cell` left the cursor at the right margin). The audit PDF
  failed for every audit with a list of problems or recommendations.
- Two contracts generated in the same second for the same client and template shared one PDF file
  on disk, so the second overwrote the first; the stored file name is now unique.
- New contracts computed the gross amount with a fixed 23% VAT; they now use the VAT rate from
  Settings (0% when the agency is not a VAT payer).
- Deleting a company failed on PostgreSQL when the company had content posts linked to tasks,
  loose tasks, costs, e-mail history or whiteboards; on SQLite (no foreign key checks) it left
  orphaned rows. `models.delete_company` now removes what belongs to the company and detaches
  the rest. Deleting a whiteboard also removes its erased elements, which the ORM cascade missed.
- After a message to the assistant, its send button showed a spinner for 8 seconds: the global
  "loading" state was applied to forms handled in JavaScript and to cancelled `confirm()` dialogs.
- The CSRF error page was always in Polish (CSRF check runs before the language is set).

### Preparing the internal code for publication

#### Added

- Optional PII masking for the AI assistant with [polanon](https://github.com/boromat/polanon)
  (`privacy.py`): the question, the history and tool results are masked, tool arguments and the
  answer are restored locally, and a masking failure blocks the request ("fail closed").
  Switched on in Settings → AI Assistant, with an optional spaCy NER mode. Client company names
  from the CRM are always masked (polanon `DenylistGuard`), also when a client is named like a
  well-known brand on polanon's allowlist: a bare name in a tool-result field has no sentence
  around it, and the rules alone let "Auto Serwis Nowak" through.
- Docstrings for the assistant's tool executors and the tool contract.
- Test suite (pytest): masking contract with a fake and with the real polanon, the assistant
  endpoint end to end, smoke tests of every main screen on seed data, encryption at rest,
  Cloudflare Access mode, finance helpers, audit scoring and the main forms.
- GitHub Actions CI on Ubuntu (Python 3.12, 3.13) and Windows, with a pyflakes lint (ruff);
  unused imports removed.
- `OPENROUTER_URL` setting (any OpenAI-compatible endpoint, e.g. LiteLLM or a local model),
  `DATABASE_URL` setting, `requirements-dev.txt`, `pytest.ini`, `.gitattributes`.
- README in Polish and English with a 1920x1080 demo GIF (fictional seed data only),
  `docs/ARCHITECTURE.md`, `SECURITY.md`.

#### Changed

- The Google Maps API key and the OAuth client secret are now encrypted at rest (Fernet), like the
  other secrets. Plain-text values from older databases are still read.
- In development, without `FERNET_KEY`, the Fernet key is generated into
  `instance/fernet_dev.key` instead of being written to the database in the middle of a flush.
- Assistant history in the session cookie is capped (8 entries, 600 characters each) to stay under
  the browser's cookie size limit.
- `SQLAlchemy` is pinned (`2.0.57`); Windows scripts create and use `.venv`.
- No deprecated APIs left: `datetime.utcnow()` replaced by `models.utcnow()` (the same naive UTC
  value, so stored data is unchanged), `Query.get()` / `get_or_404()` by `db.session.get()` /
  `db.get_or_404()`. The test suite (including a crawl of every GET route) runs without warnings and turns these deprecations into errors.
- Rewritten `docs/DEPLOY.md`; neutral example profiles, e-mails and `.example` domains in seed data.

#### Fixed

- `scripts/seed_test_data.py` crashed on a fresh database (Fernet key committed inside a flush)
  and on the Windows console (`cp1250` could not print arrows); it now also runs from the
  repository root.
- With `CF_ACCESS_ENABLED=true` a profile cookie no longer works without the Cloudflare Access
  header, so it cannot bypass `ALLOWED_EMAILS`.
- Stored XSS: knowledge base articles were rendered from Markdown without sanitising; calendar
  events, board names and Google Places results were inserted into JavaScript/HTML unescaped.
- Settings: the "Ogólne" and "Finanse" tabs posted the same section, so saving one blanked the
  other; saved API keys and the OAuth client secret are no longer printed into the page source.
- A 0% VAT rate (exempt) was silently saved as 23%.
- "Usuń" on the company card saved the form instead of deleting (nested `<form>`).
- Dashboard links used `?range=` / `?status=`, which the task list ignores.
- The assistant read a non-existent `contact_phone` field and offered a payment kind the model
  layer does not know.
- PDF generation: removed the runtime font download from GitHub and a broken Helvetica fallback
  (the DejaVu fonts ship with the repository).
- PWA manifest pointed to PNG icons that did not exist; removed an unused legacy template.
- Generated retainer payments used a hard-coded 23% VAT instead of the rate from Settings, and
  ignored "Jestem VAT-owcem"; a saved 0% rate was shown (and re-saved) as 23 in the form.
- Markdown preview in the editor: quotes were not escaped and any link target was accepted
  (`javascript:`), so previewing someone else's text could run script.
- Logout accepted GET, so a link from another site could log a user out; it is POST-only now.
- Seed data: retainer payment titles follow their (relative) dates instead of fixed 2026 months.
- User names and colors are escaped before going into `innerHTML` (mentions, whiteboard cursors).
- The FullCalendar stylesheet link returned 404 on every calendar page (FullCalendar 6 injects its
  CSS from JavaScript); removed.

#### Security

- Subresource Integrity (`integrity` + `crossorigin`) on every pinned jsDelivr asset, with a test
  that fails when a new CDN tag has no hash; service worker cache version bumped.

- Tailwind is built locally (`tailwind.config.js`, `static/css/tailwind.css`, 22 KB minified) instead
  of the Play CDN, which compiled CSS in the browser and could not carry SRI. Full-page screenshots
  of 23 screens before and after are pixel-identical; a CI job fails when the committed CSS is
  out of date.

#### Performance

- Dashboard: the sparklines, streak and pipeline counters run 3 queries instead of up to 80
  (same results, checked before and after).
- SQLite indexes for the filters used by the dashboard, lists and the assistant
  (`models.ensure_indexes`, created idempotently on start).

#### UI

- Gender-neutral activity labels ("utworzył(a)", "Utworzone przez"), clearer profile picker copy.
