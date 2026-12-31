# Changes log

Every change made to the project, newest first: what changed, in which file, and why.

---

## 2026-12-30: 17 more kinds of work, each from its division's own tenders

- **Added**: Chandrapur air conditioning, CCTV, sound system and lift; Kolhapur air conditioning, CCTV, D.G. set,
  fire, lift and LAN; Nashik transformer, D.G. set and CCTV; Dhule fire, lift and heat pump (new); South Mumbai LAN.
  Nothing is taken from another division: a kind of work without a tender of that division is not offered.
- **What each has**: its usual periods, the papers it asks for and, where the tender has them, its own clauses
  (`labels=` in `clauses_A.txt`). What was corrected, left out or must be decided is in each `corrections_A.md`.
- **The DTP names the works that were picked** (`{works}`, `{periods}`, `{registration}`, `{also_asked}`). Chandrapur's
  said "AMC, E.I., Works" in every tender.
- **Usual time limits** from the list of the divisions' tenders of 2026: Chandrapur EI 180 days, Kolhapur EI and
  transformer 100, Amravati EI 100, CCTV and D.G. set 180. Drafts keep the values they have.
- **New in a work type's file**: `short`, `not_asked`, `in_second_period`; in a format's: `registration`,
  `second_period`. When two works ask for the same paper, the check of either one stays.
- **To switch on**: import the clauses of Chandrapur, Kolhapur, Nashik, Dhule and South Mumbai A again
  (`python scripts/import_clauses.py chandrapur A ../domain/tender_templates/chandrapur/clauses_A.txt`), then
  restart the API and the worker. No migration.
- **Tests**: `tests/test_added_work_types.py`.

## 2026-12-30: The Word file is edited in the app before the PDF is made

**Generate** now stops at the Word files of the DTP and the notice. The officer changes them in a Word
editor inside the app (Collabora Online, on our own server), then presses **Make the PDF**. What they
changed is listed before the approval; they confirm the list, and it is in the draft's history.

- **To switch on**: `alembic upgrade head` (`3b7d9e2f5a18`); build and start the editor with
  `docker compose --env-file .env up -d --build office`; the `OFFICE_*` and `APP_URL` settings of
  `.env.example`; build the backend image again (fonts). Without `OFFICE_URL` the PDF is made at once, as before.
- **Rules**: an edit of legal text, an amount or a date is a warning, not a block. "Generate again" starts
  from the template: edits stay in their own version. An approved version can't be edited.
- **Safety**: the editor gets a key for one document only. It ends with the officer's sign-in. Printing and
  export are off in the editor; an outside AI service can't be connected.
- **The free edition (CODE)** shows a "what's new" window once in each browser, and its maker advises the
  paid edition for real use.
- **Index**: page numbers are fields now, in all divisions: they follow when pages move.
- **South Mumbai format A looks like the published DTPs**: `look` in `format_A.yaml` (fonts, sizes, table
  columns), `documents/look.py` and `docx_styled.py`. Import its clauses again:
  `python scripts/import_clauses.py south_mumbai A ../domain/tender_templates/south_mumbai/clauses_A.txt`.
  The other divisions keep their plain look until theirs is measured.
- **New marks in clauses**: `++underlined++`, `~~italic~~`, `!!red!!`, `^^small^^`, `---` a line, `@24` empty
  space, and table cells `<` and `^` that join the cell before or above.
- **Tests**: `tests/test_word_editing.py`.

---

## 2026-12-29: Officers stay signed in while they work

Everyone was signed out exactly 30 minutes after login, also in the middle of a form, and did not
come back to their page. Now the sign-in renews itself unnoticed.

- **How long**: the access token 15 minutes; the sign-in 12 hours from login, or 7 days with "Keep me
  signed in" (without it, it also ends with the browser). No limit on idle time.
- **New table** `refresh_tokens`: run `alembic upgrade head` (`8d5a2c7e1f46`) **before** starting the new
  backend, or nobody can sign in. An existing `.env` with `ACCESS_TOKEN_MINUTES=30` keeps 30 minutes.
- **Backend** (`app/modules/identity/sessions.py`): `POST /auth/refresh` and `POST /auth/logout`. A refresh
  token is stored only as a hash and works once. If a used one comes back after more than 60 seconds,
  that whole sign-in ends (`auth.refresh_token_reused` in the audit log); within them, tabs and parallel
  requests each get their own. Signing out, deactivating a user and another password end it too.
- **Website** (`src/lib/session-tokens.ts`): `src/proxy.ts` renews before pages and form buttons,
  `getFreshToken()` in the routes under `src/app/api`, and `KeepSignedIn` while the officer types. When the
  sign-in is really over, the login page leads back to the page the officer was on.
- **Tests**: `tests/test_refresh_tokens.py`.

---

## 2026-12-29: Five more divisions make their tenders from clauses

Dhule, Nashik, Kolhapur, Chandrapur and Amravati have their own folder in `domain/tender_templates/`,
each made from that division's own published tenders: offices, money rules, form, kinds of work,
clauses and a list of what was corrected (`corrections_A.md`). **No division has proofread its text.**
Nanded keeps its older form.

- Load the clauses of each: `python scripts/import_clauses.py dhule A ../domain/tender_templates/dhule/clauses_A.txt`
  (the same for `nashik`, `kolhapur`, `chandrapur`, `amravati`).
- **Text that is struck out** in the published DTPs is not printed as valid (Chandrapur clauses 11 and
  54, Amravati clauses 11 and 12, Kolhapur's solar condition).
- **Turnover** can be a share of the work's value in one year (Amravati), counted as the bid check does.
- **Checks**: text that starts a page with its own number, and a table row split over two pages, are found.
- `tests/test_golden_divisions.py` makes eight of their published tenders again.

---

## 2026-12-29: The create-tender screens work with the clause backend

The new screens (setup, calculated values, sub-works, bidder documents, clauses) and the backend did
not agree in several places; a draft with a setup made the drafts pages fail. Now they do:

- **Divisions**: one list. A division without a setup yet starts its older form.
- **A maintenance contract alone** can't be started: the screen says to choose the maintained work too.
  It has no table of items.
- **Periods** (time limit, defect liability) are in "Cost and deposits" only, with their rule.
- **Bidder documents**: an unticked one stays in the form (`included: false`) and is left out of the DTP
  and the checklist; the allowed limits are shown; the note of an own requirement is printed.
- **Edited Word file**: `check-upload` tells by itself whether it is the DTP or the notice.
- **Waiting times**: Generate and Approve wait up to 3 minutes (approval gave up after 8 seconds). If
  LibreOffice is missing, the officer reads that, not "the system is not reachable".
- `setup.work_types` is a list of keys; `setup-options` gives the sections of each format.
- For other divisions the engine also knows: a deposit counted from the EMD, a liability period with the
  time limit added, a Schedule B with other columns (rates in words), credit items (negative rates).

---

## 2026-12-29: Create tender from clauses, as Word files (backend)

A new draft is no longer one past tender's PDF with values stamped on it. The officer picks a
division, an office and one or more kinds of work; the DTP is built from standard clauses and
comes as Word and PDF. Old drafts keep the old way until they are finished.

- **New tables** `clauses` and `clause_labels`: run `alembic upgrade head` (`6c1e8f4a2d95`), then
  `python scripts/import_clauses.py south_mumbai A ../domain/tender_templates/south_mumbai/clauses_A.txt`
  and the same with `B` and `clauses_B.txt`.
- **LibreOffice** is needed for the PDFs (it is in the Dockerfile; `SOFFICE_PATH` if it is elsewhere).
- **A division's files**: `domain/tender_templates/south_mumbai/` (offices, money rules, form, kinds
  of work, Word style, BOQ). Another division is another folder.
- **Worked out by rule**: estimated cost, EMD, security deposit, fee, periods. The officer may change
  them (a warning, not a block), except the estimated cost, which is the Schedule B total.
- **Checks** on the finished files: every value and the locked legal text, places and words of other
  tenders, the index against the real pages, empty pages, the BOQ amount. A failed one blocks
  approval.
- **Proof**: `tests/test_golden_tenders.py` makes eight published tenders again and compares the
  text (the published text is in `tests/fixtures/published/`). It needs LibreOffice, else it is skipped.
- **API**: `GET /tender-drafts/setup-options`, `PATCH .../setup`, `POST .../check-upload`,
  `?format=docx` on downloads, and `/clauses` for admins.
- The tender made from a draft gets its checklist from the form's bidder documents.

Only South Mumbai has clauses: format A (City, Malabar Hill, Navin Vidhan Bhavan) and format B
(Mantralaya). The division has not proofread the text: `corrections_A.md` and `corrections_B.md` in
`domain/tender_templates/south_mumbai/` list what differs from the published DTPs.

---

## 2026-12-24: Upload tender with any files, and scans that are not lost

**Upload tender.** The three boxes (DTP, notice, BOQ) are gone. The officer adds one PDF or
several files, unsorted; each shows what it contains, one click corrects it. The details are
filled in with the page and the printed words, can be edited, and "Create tender" saves what is
on the screen. This screen was made on 23 Dec in another folder, never committed and lost in a
branch switch; it was restored from that chat's log and joined with the newer code here.

- `ai/paper_facts.py` finds the details (table by position, then labels, then
  `ai/tender_facts.py`); `ai/page_rows.py` reads a page row by row; `services/tender_papers.py`
  checks and reads the files; `POST /tenders/read-papers` saves nothing. No AI unless a detail is
  missing. A scanned page has no text and gives nothing.
- `POST /tenders/upload` now takes `files` (and `kinds`), not `dtp`, `notice` and `boq`.
- Warns if the reference, or the same file, is already in Tenders.

**Scan of a bid.** What the AI read is kept when a file is deleted (new table `saved_readings`:
run `alembic upgrade head`, `7a4d2c9b1e63`), so the same file is scanned again without the AI. A
big PDF whose scan failed no longer asks "Choose document type".

---

## 2026-12-24: Signatures step, and screen fixes for the demo

**Signatures.** A bid now has four steps: Upload, Checklist, Signatures, Results. The system
collects the signatures in the bidder's files. Every one starts as "to review". When an officer
approves one, those at least 88% alike pass with it; those from 66% are only shown beside it, to
tick by hand. All others stay to review. An officer's own decision is never changed by the
system. Results shows how many are left, and so does the question before the final result (a
warning, not a block). It compares looks only: it cannot prove who signed, and can miss one.

- New table `bid_signatures`: run `alembic upgrade head` (`5f1c9e2d7a40`).
- `services/signatures.py` finds and compares, `services/signature_review.py` has the limits and
  the rules, `jobs/find_signatures.py` runs after the page words, `api/routes/signatures.py`.
- Website: `signatures-step.tsx`, `signature-board.tsx`, `lib/signature*.ts`.

**Checks.** A "met" whose own reason says that it is not met becomes "Needs review" (for new
checks; stored results are not changed). When the system's answer changes after an officer's
decision, the screen shows the new one, but a "no" never becomes a pass by itself.

**Letter to the bidder.** No internal page labels. A payment names what is wrong; one taken by the
portal after our closing date asks for the extension notice and is not called late.

**Screens.** Reports and Price Evaluation count every bidder. Help has answers for officers. Own
pages for "not found" and errors. Marathi names for the standard checks. The page beside a
requirement no longer moves the whole window.

---

## 2026-12-24: Break-it testing: wrong input, huge files, Marathi PDFs, clearer screens

Found by trying to break a copy of the app (thousands of wrong requests, damaged and oversized
files, the whole officer flow), then fixed.

1. **Crashes.** Wrong or extreme input gives a clear answer instead of "Internal server error":
   text and number limits, years from 1990 to 20 years ahead, database refusals (422), and a
   database or storage that is down (503, try again). A very long `X-Request-ID` is replaced.
2. **Login.** 10 wrong passwords in 15 minutes: wait (429).
3. **Files.** One page with a huge paper size used up the API's memory. No page is drawn above
   5000 pixels, and pictures above 120 megapixels are refused. The same file twice for the same
   bid is refused (409) unless its reading failed. Marathi file names stay complete.
4. **Marathi in PDFs** was printed as black boxes in the report and the shortfall letter. It is
   now printed correctly; without the font there is a clear message. Long rows continue on the
   next page. **Needs rebuilt images** (`fonts-lohit-deva`, `uharfbuzz`).
5. **Priced BOQ.** More column headings are understood ("Sr.No", "Item No.", Marathi), items
   like "1(a)" are counted and "Total" rows are not.
6. **Shortfall.** The reply date must be from today to one year ahead (1970 was accepted).
7. **Screens.** Home and Reports show real counts, and "-" where there is no value. A decided
   requirement shows "Officer's answer: ..."; one sent to the bidder is counted as "asked", not
   as "Needs review". The step bar fits a phone.

| File | Change |
|---|---|
| `backend/app/core/errors.py` (new), `core/middleware.py`, `schemas/text.py` and the schemas using it, `tender_docs/template.py` | Limits and clear errors |
| `backend/app/api/routes/auth.py`, `users.py` | Login limit, office name |
| `backend/app/ai/pages.py`, `jobs/inspect_document.py`, `api/routes/documents.py`, `services/document_upload.py` | Huge pages, same file twice, file names |
| `backend/app/reports/fonts.py` (new), `technical_pdf.py`, `shortfall_letter.py`, `api/routes/reports.py`, `shortfall.py`, `Dockerfile`, `pyproject.toml` | Marathi in PDFs |
| `backend/app/price/boq_sheet.py` | BOQ headings and rows |
| `backend/app/schemas/shortfall.py`, `frontend/.../shortfall/shortfall-dialog.tsx` | Reply date |
| `frontend/src/lib/data.ts`, `page-list.ts`, `price-evaluation.ts`, `auth.ts`, `auth-actions.ts`, officer Home, tender list and Reports pages, `results-board.tsx`, `results-step.tsx`, `step-bar.tsx`, `login-form.tsx`, `i18n/dictionaries/*.json` | The screens |

Tests: `test_input_limits.py`, `test_price.py`, `test_report_pdf.py`, `test_oversized_files.py`
(new), `test_auth.py`, `test_shortfall.py`, `test_tenders.py`.

---

## 2026-12-23: Shortfall letter as Word or PDF, for bidders without an email

Asked for by the officer: often there is no email address, so the missing documents must go on
one letter that can be shared by hand.

1. **Letter.** "Add to shortfall" now lists every requirement that is not met or not verified with
   its reason. The officer ticks, edits the reasons and downloads one letter: Word (to edit) or
   PDF. It has the office, bidder, tender, a table (document, status, reason, tender page) and
   room for the letter number and signature. Downloading changes nothing on the bid.
2. **Reasons.** An officer's note comes first, then what the AI saw. Sentences about the program's
   own working are replaced by a standard sentence. The email shows the same reasons.
3. **Email is optional.** Without it the shortfall is saved as "Letter shared by hand"
   (`by_hand`): no email is sent, and the bid waits for documents as before. The letter can be
   downloaded again from the shortfall panel.
4. A letter with Marathi text can only be Word: the PDF font has no Marathi letters, and the
   screen says so.

| File | Change |
|---|---|
| `backend/app/reports/shortfall_letter.py` (new) | The letter as Word and PDF |
| `backend/app/services/shortfalls.py`, `shortfall_email.py`, `schemas/shortfall.py`, `api/routes/shortfall.py`, `jobs/send_shortfall_email.py` | Reasons, `GET .../shortfall/items`, `POST` and `GET .../shortfall/letter?format=docx\|pdf`, optional email |
| `backend/app/models/shortfall.py`, `models/enums.py`, `migrations/versions/20261224_3c8a5e7f1b92_shortfall_by_hand.py` | `email` may be empty, status `by_hand`. Needs `alembic upgrade head` and a restarted worker |
| `frontend/src/components/shortfall/*` (`letter-downloads.tsx` new), `app/api/.../shortfall/letter/route.ts` (new), `results-step.tsx`, `lib/shortfall-api.ts`, `shortfall-actions.ts`, `i18n/dictionaries/*.json` | The screens |
| `frontend/src/lib/save-file.ts` (new), `components/reports/generate-report-dialog.tsx` | One shared way to save a download |

Tests: `tests/test_shortfall.py` (new); the screens were checked in a browser on a copy.
`test_tender_drafts.py`: one check depended on the order of rows with the same time and failed at
random; it no longer does.

---

## 2026-12-23: Checklist values from the tender's own words, faster and more yellow marks, a true progress bar

Asked for by the officer.

1. **Checklist values.** On a real tender the closing time was the pre-bid meeting's, the EMD was
   a clause number (Rs. 25), and similar work had the standard 40/30/20 %. Code (no AI) now reads
   these from the tender's text, each with its page: closing time, tender fee, EMD, exemption,
   the similar-work percentages and the completion period in days.
   - A turnover limit can be a share of the work's **yearly value** (cost / days x 365), and N in
     the bid capacity uses the days. The verification uses the same numbers as the screen.
   - Only empty, standard or program-guessed values are filled in. An officer's value and a
     confirmed checklist never change: the screen shows what the tender prints and offers it with
     one click. If the tender prints two amounts, the officer chooses.
2. **Yellow marks.** Pages are read ahead in the background (`document.page_words`) and kept in
   the new table `page_words`. A document's title is marked. When the AI's words are its own
   summary, its amounts, numbers, dates and phrases that are printed on the page are marked. On
   the real 97-page bid 60 of 66 results are marked (23 before).
3. **Progress bar.** It counted finished steps, so it stood in the middle at 0 pages. It now
   follows the pages (0-90 %) and then the documents read (90-100 %), for each file.
4. **Dropdowns** have their own arrow with room around it, everywhere.

| File | Change |
|---|---|
| `backend/app/services/paper_values.py` (new), `ai/tender_facts.py`, `api/routes/criteria.py`, `schemas/criteria.py` | The values from the tender papers |
| `backend/app/criteria/checks.py`, `criteria/rules.py`, `services/criteria.py`, `checklists.py`, `evaluation.py` | Yearly value (`percent_of`), completion days |
| `backend/app/services/highlights.py`, `page_reader.py`, `page_words.py` (new), `models/page_words.py` (new), `jobs/read_page_words.py` (new), `jobs/runner.py`, `find_parts.py`, `extract_document.py`, `api/routes/documents.py`, `migrations/versions/20261223_9d2b6f4c8e10_page_words.py` | Marks and reading ahead. Needs `alembic upgrade head` and a rebuilt worker |
| `backend/app/services/progress.py`, `schemas/progress.py`, `frontend/.../live-checklist.tsx`, `ui/progress.tsx` | The progress bar |
| `frontend/.../checklist-form.tsx`, `checklist-step.tsx`, `results-step.tsx`, `criteria/criterion-forms.tsx`, `lib/evaluation-api.ts`, `evaluation-actions.ts`, `app/globals.css`, `i18n/dictionaries/*.json` | The screens |

Tests: `tests/test_paper_values.py` and `test_page_words.py` (new), `test_highlights.py`,
`test_live_checklist.py`, `test_document_parts.py`.

---

## 2026-12-23: Amounts corrected and marked in the document viewer; RapidOCR

Reported by the officer: "Turnover by year" on a CA certificate had no yellow mark.

1. **A wrong digit from the AI.** The page says 2,41,60,56,119; the AI copied that correctly but
   saved the number 24160561119 (ten times the amount). Every amount is now compared by code with
   the words it was read from. If exactly one amount there differs in one digit, that one is
   used, and the viewer and the document's issues say what the AI had read. Amounts written another
   way ("1.2 crore") are left alone. Files read before are corrected once with
   `python -m app.correct_amounts --apply` (without `--apply` it only shows them); it is in the
   audit log and the bidder must be verified again.
2. **The viewer looks for the value itself**: amounts, every year of a table and dates, not only the
   sentence. Marathi digits count as digits.
3. **RapidOCR** (Apache-2.0) reads a page when Tesseract did not find something: a PAN card, small
   figures, a page on its side, handwritten numbers on a Marathi licence. It runs on our own server
   and its models are in the image, which is about 400 MB bigger. A page takes 1 to 8 seconds the
   first time, then it is remembered. On the real 97-page bid 51 of 62 values are marked exactly
   (47 before); most of the rest are handwritten Marathi.

| File | Change |
|---|---|
| `backend/app/services/amounts.py`, `app/correct_amounts.py` (new), `jobs/extract_document.py` | The amount check |
| `backend/app/services/page_reader.py` (new), `highlights.py`, `api/routes/documents.py`, `core/config.py` | RapidOCR; the value itself |
| `backend/Dockerfile`, `pyproject.toml`, `requirements.txt` | `rapidocr`, `onnxruntime`, `numpy`; the Marathi model. Needs `docker compose up -d --build` |
| `frontend/src/components/verification/document-viewer.tsx`, `.../documents/[docId]/page.tsx`, `lib/tenders-api.ts`, `i18n/dictionaries/*.json` | The note about a corrected amount |

Tests: `tests/test_amounts.py` (new), `test_highlights.py`, `test_live_checklist.py`.

---

## 2026-12-23: Checklist ticks itself, the checked value in yellow on the bidder's page, designed pop-ups

Asked for by the officer.

1. **The system ticks the checklist.** "Continue to checklist" puts every clear requirement the AI
   found on the list, once per reading (`job.result["auto_added"]`), so one the officer removes
   does not come back. Left for the officer: a payment for which the tender gives two amounts, a
   value that differs from the one already entered, words that code could not find on the page,
   and general conditions. A contradictory amount is left empty. A row that still has the
   department's standard value shows a warning, not a green tick. The final "Confirm and start
   verification" stays with the officer. Nothing is ticked after a checklist was confirmed.
2. **Results show what was checked.** Every result lists each value (for example "Valid up to: 29 Nov
   2028, page 7"). A click opens that page of the bidder's file with the value in strong yellow and
   the sentence around it in light yellow. Values that were not clear come first, with their page.
   A date or amount is looked for in every way it can be written, but must match exactly: another
   amount is never marked. If it can't be found, the page says so. Code only, no AI call.
3. **Links to the tender** open the app's own page viewer with the matched sentence in yellow.
4. **All browser pop-ups** (`window.confirm`) are now one designed dialog; the other dialogs have
   the same look.
5. Fixed on the way: two requirements in one sentence (the second was dropped), and the same
   requirement in two tender files (would have been ticked twice).

| File | Change |
|---|---|
| `backend/app/services/requirements.py`, `checklist_starter.py`, `jobs/read_requirements.py`, `api/routes/criteria.py`, `schemas/criteria.py` | Automatic ticks; unclear and contradictory values |
| `backend/app/services/highlights.py`, `api/routes/documents.py` | `find_value`; a second look at double size; `GET /documents/{id}/find` |
| `backend/app/api/routes/evaluation.py`, `schemas/evaluation.py` | The checked value beside its page (added when read, not saved); the tender's own words |
| `frontend/src/components/confirm-dialog.tsx` (new), `ui/dialog.tsx`, `action-button.tsx` and the places that asked with `window.confirm` | Designed pop-ups |
| `frontend/src/components/verification/marked-page.tsx`, `lib/page-link.ts`, `lib/checked-value.ts`, `app/[lang]/officer/tenders/[id]/view/`, `app/api/documents/[id]/find/` (new) | The page with yellow marks |
| `frontend/src/components/verification/results-board.tsx`, `results-step.tsx`, `tender-requirements.tsx`, `requirement-picker.tsx`, `checklist-form.tsx`, `checklist-step.tsx`, `question-form.tsx`, `i18n/dictionaries/*.json` | The list of checked values; ticked and unclear requirements |

Tests: `tests/test_auto_checklist.py` (new), `test_highlights.py`, `test_single_bid_verification.py`,
`test_tender_requirements.py`; 457 pass. `tsc`, `eslint` and the production build are clean. Checked in
a browser on a copy of the real 97-page bid, with the AI off.

---

## 2026-12-23: Bid ID optional, live checklist, yellow marks in documents, faster "Continue to checklist"

Five changes asked for by the officer.

1. **Bid ID is optional when adding a bidder.** It can be added later on the Upload step, and is
   no longer needed to verify. Without a Bid ID or PAN nothing but the name tells bidders
   apart, so the same name twice on one tender is refused.
2. **Company name has a red star**: it is the only compulsory field.
3. **Live checklist ("Verification status")**. While files are processed, each step is ticked as
   it finishes: file opened, "Finding the documents: 40 of 112 pages" with the kinds found so
   far, then every document whose details are read. While the AI compares the bidder with the
   checklist, every requirement is listed and ticked. A tick means "checked", not "passed". The
   browser asks every 1.5 seconds (`GET .../bids/{id}/progress`); jobs save how far they are
   with `JobContext.show()`. It replaces the spinner that refreshed the whole page every 4 s.
4. **A document opens with the words the AI read marked in yellow.** A click on a document in the
   Upload step opens a page of its own (new tab): its pages, and the list of what was read. A
   click on a detail shows its page and marks it more strongly. The AI saved the words and the
   page but not the place, so code finds it (`app/services/highlights.py`): in the page's text,
   or on a scan with Tesseract (English and Marathi) on our own server. No AI call, nothing
   leaves the server. On the real 112-page bid 64 of 68 values were on pages without any text.
   Words that do not match well enough are not marked, and the page says so: a mark in the
   wrong place is worse than none. Handwriting and blurred photos usually stay unmarked.
   (Fixed the same day: a picture that arrived before the page was ready was never seen as
   loaded, so its marks were missing and the spinner stayed.)
5. **"Continue to checklist" took 19 s, now 1 to 2 s** (the backend call: 19.2 s -> 0.2 s).
   About 11 s went on searching the DTP for clauses with pypdf (now pdfium: 5.7 s -> 0.2 s on
   the same DTP) and 8 s on the AI reading the tender notice. That reading is now done by the
   worker while the first bidder's files are processed (job `tender.checklist_values`): the
   same single call, only earlier. Its values are used only if the tender papers have not
   changed since, and no checklist is made before the officer opens it.

| File | Change |
|---|---|
| `backend/app/services/highlights.py` (new), `api/routes/documents.py` | Places of words; `GET /documents/{id}/highlights` |
| `backend/app/services/progress.py`, `schemas/progress.py` (new), `api/routes/evaluation.py` | `GET .../bids/{id}/progress`; Bid ID no longer needed to verify |
| `backend/app/jobs/context.py`, `find_parts.py`, `check_bid.py`, `runner.py`, `app/ai/find_parts.py`, `app/ai/match.py` | Save progress after every AI answer |
| `backend/app/services/checklist_ahead.py`, `jobs/read_checklist_values.py` (new), `api/routes/criteria.py`, `tenders.py`, `services/checklists.py` | The notice read ahead; clause search with pdfium; the same name twice refused |
| `backend/Dockerfile` | Tesseract with English and Marathi (image about 150 MB bigger) |
| `frontend/src/components/verification/live-checklist.tsx`, `document-viewer.tsx`, `lib/forward-json.ts` (new), `page-view.tsx` | The live checklist; the viewer; marks on a page |
| `frontend/src/app/[lang]/officer/tenders/[id]/bids/[bidId]/` | Upload and results steps; new `documents/[docId]` page |
| `frontend/src/components/add-bid-form.tsx`, `i18n/dictionaries/en.json`, `mr.json` | Optional Bid ID, red star, texts |
| `backend/tests/test_highlights.py`, `test_live_checklist.py` (new) | 21 tests |
| `backend/tests/test_criteria.py` | A test relied on the order of rows without sorting them, and failed now and then |

Checked in a browser with the sample documents (24 pages) and the real bid's scans. Full suite 428
passed; ruff, mypy, eslint and the production build are clean. The prompts, the rules and the
AI's answers are not changed, so the AI quality test was not run.

---

## 2026-12-23: The old tender's estimate number is refused in the form, not after generating

**Why**: an officer entered `2185/2026-27` as the estimate number in a Dhule draft. The
documents were made, then the check "Old tender's details removed" failed with "Still in the
document: ['2185/2026']" and the version could not be approved. It read like a fault or lost
data. The blank was clean: the number came from the form, which suggested it ("For example:
2185/2026-27"). Six formats suggested the estimate number of the tender they were made from,
which their own check refuses.

**Change**:
- The six formats show a made-up estimate number as the example, in the division's own style.
  Only the hint changed: what the documents print is the same, so no new template version.
- An estimate number that contains one of the old tender's details (`must_not_contain`) is now
  an error on the field: "2185/2026" is from the old tender. Enter your own estimate number.
  "Generate documents" waits until it is changed.
- The check of the finished DTP is as strict as before; its message is now "From the old
  tender: 2185/2026".

| File | Change |
|---|---|
| `domain/tender_templates/{dhule,nashik,amravati,chandrapur,kolhapur,nanded}_b1_v1/template.yaml` | `estimate_no` example |
| `backend/app/tender_docs/template.py` | `old_tender`: the `must_not_contain` texts of all documents |
| `backend/app/tender_docs/values.py` | `check_values` refuses them in the estimate number |
| `backend/app/tender_docs/generate.py` | Wording of the failed check |
| `backend/tests/test_tender_divisions.py` | The old numbers are refused; every format's examples can be used; the finished DTP is still checked |

Full suite 407 passed; mypy clean.

---

## 2026-12-12: Claude refused the tender requirements answer shape ("AI could not read the tender papers")

**Why**: with `AI_PROVIDER=anthropic`, making the checklist from the tender papers always
failed: Claude answered 400 "Enum value 'contractor_declaration' does not match declared type
['string', 'null']". The requirements shape has `document_type` = one of the submitted
document types, or null; Claude does not accept a list of allowed words on a "text or null"
field. OpenAI does, so this only showed after the switch to Claude.

**Change**: `backend/app/ai/llm.py`: for Claude, such a field is always sent as plain text
whose allowed words are the same list plus "" (the null left out), and "" in the answer is
turned back into null (the same stand-in already used for shapes with many "or null" fields).
OpenAI calls are not changed. Checked: the shape sent for the requirements has no such field
left (no AI call), ruff and mypy. Not run: tests, an AI call.

---

## 2026-12-12: Price evaluation: priced BOQ upload, L1/L2/L3 ranking, comparative statement (Excel)

**Why**: after the technical result, the officer ranks the qualified bidders by price and
keeps a comparative statement like the e-tender portal's BOQ comparative chart. Until now the
Price Evaluation page showed the qualified bidders as "sealed", with no way to enter prices.

**Flow** (Price Evaluation, one tender; only bids finalised as qualified, as before):
1. **Upload priced BOQ**: for each qualified bidder, the officer uploads the bidder's priced BOQ
   (Excel .xls/.xlsx, downloaded from the portal after Envelope 2 is opened). The backend reads
   the item rows (Sl. No., description, quantity, units, estimated rate, bidder's rate) by their
   column headings. No AI. The file is read and **not stored**; only the rates are kept, in
   `tenders.details["price"]` (no new table, no migration). The first BOQ sets the tender's item
   list; every other BOQ must have the same items and quantities, or it is refused with a plain
   message (e.g. "No rate for item(s) 1.03"). Amount = quantity x rate; total = sum.
2. **Rank bids**: possible once every bid has its final technical result and every qualified
   bidder's BOQ is uploaded. Lowest total = L1; equal totals share a rank ("L1 (tie)", the
   officer decides as per rules). Ranking locks the prices and sets each bid's quoted amount
   (so the other Price Evaluation screens show the ranking).
3. **Re-open prices**: removes the ranking (and the quoted amounts) so a BOQ can be changed; a
   reason is required. If a bidder's technical result changes after ranking, the page says the
   ranking is out of date and the Excel can't be made until it is ranked again.
4. **Download comparative statement**: an .xlsx in the layout of the portal's chart (tender
   block, Sl.No / Description / Qty / Units / Estimated Rate, Rate + Amount per bidder, L1
   Amount + L1 Vendor per item, Total in Figures, "Lowest Amount Quoted BY"). Two differences
   from the portal's sheet: the first line is the office the officer types (our file is not the
   portal's), and there is a "Rank" row (L1, L2, ...) under the totals. Bidders are in rank
   order. Made fresh on each click and **not stored**.

Every upload, removal, ranking, re-opening and download is in the audit log
(`price.boq_uploaded`, `price.boq_removed`, `price.ranked`, `price.reopened`,
`price.comparative_downloaded`). Officers and admins make changes; evaluators can only view.

| File | Change |
|---|---|
| `backend/app/price/boq_sheet.py` (new) | Reads a priced BOQ Excel: finds the heading row and columns, returns the item rows |
| `backend/app/price/sheet.py` (new) | The price sheet in `tenders.details["price"]`: checks a BOQ against the items, totals, ranking with ties |
| `backend/app/price/comparative_xlsx.py` (new) | Builds the comparative statement (openpyxl) |
| `backend/app/schemas/price.py` (new) | API shapes |
| `backend/app/api/routes/price.py` (new) | `GET /tenders/{id}/price`; `POST`/`DELETE .../price/bids/{bid}/boq`; `POST .../price/rank`, `.../price/reopen`, `.../price/comparative` |
| `backend/app/main.py` | Price routes added |
| `backend/pyproject.toml` | `openpyxl` moved from dev to main dependencies; mypy: no stubs for openpyxl |
| `frontend/src/lib/price-api.ts` (new) | Reads the price sheet |
| `frontend/src/app/api/tenders/[id]/price/[...path]/route.ts` (new) | Passes uploads, rank, re-open and the Excel download to the backend with the login |
| `frontend/src/components/price/*` (new) | Priced BOQ panel (upload / replace / remove, Rank bids); download and re-open dialogs |
| `frontend/src/app/[lang]/officer/evaluations/[ref]/page.tsx` | Shows the panel before ranking; rank labels with ties, who ranked and when, the out-of-date warning, the download and re-open buttons |
| `frontend/src/lib/price-evaluation.ts` | Equal prices share a rank |
| `frontend/src/i18n/dictionaries/en.json`, `mr.json` | `priceEval` labels (the Excel itself is in English) |

**Fix (same day)**: the first version froze rows 1-8 and columns A-B. The merged title rows
cross that line, so in Excel the title was cut and the heading block showed twice while
scrolling. The freeze is removed (the portal's sheet has none); the headings still repeat on
every printed page.

**Change (same day): live Excel formulas.** So an officer who corrects a rate or a quantity in
the downloaded file does not have to redo the rest by hand, every worked-out cell is now an
Excel formula; the layout, columns and colours are unchanged:
Amount `=IF(F10="","",ROUND($C10*F10,2))` (Qty x Rate, to paise, as the system works it out);
Total in Figures `=SUM(...)`; L1 Amount `=MIN(...)`; L1 Vendor (every bidder at the lowest
amount, joined with ", "); Rank (lowest total = L1, equal totals share a rank with "(tie)", as
in the system); "Lowest Amount Quoted BY" (name and total of the lowest). A hidden sheet "Calc"
holds the bidders' names and totals side by side for the rank formulas. Only functions that
work in every Excel version are used. Edits in the file do not change the ranking in the
system (that still needs Re-open prices). Text from files or people (e.g. a description
starting with "=") is always written as text, never as a formula. Checked in Excel with DEMO
data: the formulas give the system's totals and ranks; changing a rate moved L1, L1 Vendor
and the lowest line; equal totals showed "(tie)"; changing a quantity changed the amounts.
Files: `backend/app/price/comparative_xlsx.py`, `backend/app/api/routes/price.py` (the sheet
no longer needs the ranks passed in).

**Needs**: the api and worker images rebuilt (`docker compose build api worker`) for openpyxl;
done locally. Not built: typing rates by hand (only upload); the BOQ reader was written
without a sample priced BOQ from the portal, so a file with unusual headings may be refused
and need a small change. Checked: type-check and lint (mypy, ruff, tsc, eslint). Not run:
tests, the browser.

---

## 2026-12-12: AI model changed to gpt-5.4-mini (gpt-5-mini and gpt-5 were shut down)

**Why**: OpenAI shut down `gpt-5-mini` and `gpt-5` on 2026-12-11 (deprecations page; notice
2026-06-11). From then on every AI step failed with "404 - The model `gpt-5-mini` has been
deprecated", e.g. a bidder's merged PDF stopped after the file check (`document.find_parts`
failed). The model list for our key no longer has either model.

**Change**: both the everyday model and the second-try model are now `gpt-5.4-mini` (one model
for everything, as decided; `gpt-5.6-luna` and then `gpt-6.1-terra` were used briefly the same
day). The flow, the prompts, the flex tier and the reasoning effort ("low") are unchanged. The
reasoning effort is now also sent to `gpt-6...` model names (it was sent only to names starting
with "gpt-5" or "o"), so a later switch to a gpt-6 model keeps the calls the same.

**Price** (OpenAI pricing page, per 1M tokens, flex tier): `gpt-5.4-mini` $0.375 input /
$0.0375 cached / $2.25 output; the old `gpt-5-mini` was $0.125 / $0.0125 / $1.00. About 2-3
times the old cost. Not measured yet: whether its results equal the old model's
(`make ai-eval-pipeline` compares with the saved gpt-5-mini runs).

**Not changed**: the cost estimate table in `app/ai/usage.py` has no `gpt-5.4-mini` row, so its
reports price these calls as `gpt-5` (an estimate only; the AI work is not affected).

| File | Change |
|---|---|
| `.env` (not in Git), `.env.example` | `AI_MODEL` and `AI_MODEL_HARD` = `gpt-5.4-mini` |
| `backend/app/core/config.py` | Same defaults |
| `backend/app/ai/llm.py` | Reasoning effort also sent to `gpt-6` model names |

Everyone working on the project must change their own `.env` the same way. Checked: the model
list (no AI call). Not run: tests, an AI call.

**Merged with "Claude (Anthropic) as the AI provider"** (time-optimization, 9a11818, same
day): their provider setup is kept (`AI_PROVIDER` = openai or anthropic, empty `AI_MODEL` =
the provider's default, `AI_MODEL_SECOND_READING`). The OpenAI default in `DEFAULT_MODELS`
(`backend/app/core/config.py`) and the note in `.env.example` were changed from `gpt-5-mini` /
`gpt-5` (shut down) to `gpt-5.4-mini` for both. A `.env` with `AI_PROVIDER=openai` and
`AI_MODEL=gpt-5.4-mini` works as before. The api and worker images need a rebuild for the new
`anthropic` package. `backend/tests/test_anthropic.py` now expects `gpt-5.4-mini` as the OpenAI
default (it expected `gpt-5-mini` / `gpt-5`).

---

## 2026-12-11: Technical evaluation report (PDF), made on request and downloaded

**Why**: after technical evaluation the officer has to record each bidder's result on the
e-tender portal, usually with a typed report. Now the app makes that report: an English A4 PDF
with each bidder's result and the reason, ready to sign and upload. Envelope No. 2 is still
sealed at this point, so the report never contains a price. The PDF is **not stored**: it is
made fresh each time and downloaded straight away. No database change.

**The PDF** (`app/reports/technical_pdf.py`, ReportLab, built-in Helvetica):
- Table 1, tender details: reference no., name of work, office / division, estimated cost,
  Envelope No. 1 opening date, bids received.
- Table 2, result: Sr, bidder, bid ID, Qualified / Not qualified / Pending, reason if not
  qualified.
- Table 3, sign-off: role, name, designation, and blank signature and date columns (tall rows
  to sign by hand); place below.
- Every page: office and tender reference at the top; tender reference, generated time (IST),
  "Page X of Y" and "Envelope No. 2 has not been opened. No price information." at the bottom.
- A large "DRAFT" mark (and "DRAFT-" in the file name) when some bidder has no final result.

**What it says** (`app/reports/technical.py`): Qualified / Not qualified from the bid's final
status; anything else (shortfall, clarification, not finalised) is Pending, and the report is a
draft. The reason lists each mandatory requirement the officer finalised as not met: the
officer's note where there is one, otherwise the system's reason without the sentences about
what the AI saw (the officer decides, the report does not speak of the AI). No AI is called.
Each report made is audited (`report.generated`: who, when, draft or final, each bid's result).

**On screen**: on the tender's bidders page, for tender officers and admins, a "Technical
evaluation report" card with "Generate report". Its form asks for what the tender record does
not hold (office / division, Envelope No. 1 opening date, place) and the sign-off people
(prepared by is filled with the officer's name); "Create and download PDF" downloads it. Labels
in English and Marathi; the PDF itself is English only.

**To use it**: the backend image must include ReportLab (now a main package); rebuilt.

| File | Change |
|---|---|
| `backend/app/reports/__init__.py`, `technical.py` | New: each bid's result and reason |
| `backend/app/reports/technical_pdf.py` | New: draws the A4 PDF (three tables, page header/footer, page count, draft mark) |
| `backend/app/schemas/report.py` | New: `ReportCreate` (office, opening date, place, 1-10 signatories) |
| `backend/app/api/routes/reports.py` | New: `POST /tenders/{id}/evaluation/report` returns the PDF (officers and admins) |
| `backend/app/main.py` | Registers the reports router |
| `backend/pyproject.toml` | `reportlab` moved from dev to main packages; mypy ignores its missing type hints |
| `frontend/src/app/api/tenders/[id]/report/route.ts` | New: passes the request and the PDF through with the login |
| `frontend/src/components/reports/report-card.tsx`, `generate-report-dialog.tsx` | New: the card and the form; the PDF downloads in the browser |
| `frontend/src/app/[lang]/officer/tenders/[id]/bidders.tsx`, `page.tsx` | The card on the bidders page, for officers, once there are bidders |
| `frontend/src/i18n/dictionaries/en.json`, `mr.json` | `evalReport` labels |

Checked: backend ruff and mypy, frontend tsc and eslint. Not run: tests, browser.

---

## 2026-12-12: The AI reads hard pages itself instead of asking the officer

The technical evaluation said "Hard to read or not read. Check these pages yourself" for 8
pages of a real bid (65, 73-81). The pages were not bad scans (150 dpi), and the officer's
help was not needed. There were three general causes (`app/ai/pages.py`,
`app/ai/find_parts.py`, `app/ai/extract.py`):

- **A scan with an OCR layer was sent as its OCR text only, never as a picture** (pages 2-3
  and 73-81). OCR jumbles the columns of a balance sheet, so the AI called the page hard to
  read. For labelling, such a page is now drawn too. The AI gets the picture, and the OCR
  text marked "may be wrong".
- **A closer look before a person is asked.** A scanned page the AI finds hard to read, or
  writes no notes for, is sent again as two halves (`halves`, about 1 megapixel each). The
  model shrinks a whole page to about 1.15 megapixels, so the halves are seen at full detail.
  A page stays "hard to read" only if a name, number, date, amount, total or signature still
  cannot be read. A few unclear small figures in a long table no longer count.
- **A page scanned sideways or upside down** (page 65: a licence booklet photographed at
  90 degrees) is turned upright (`turned`) and read once more, if the closer look says it
  is turned.

On the real pages (1-3 and 63-81, two runs), no page stayed "hard to read" and none was left
without notes. Before, 8 pages were flagged. The closer look costs about one Haiku call per
hard page. It runs alongside the existing page checks, so it adds little waiting.

Quality test (3 runs): 40/40 verdicts, 0 false MET, 0 false NOT_MET, no verdict changed,
$0.0072 per bidder. Tests: 8 more in `tests/test_page_pictures.py`. Full suite 393 passed.

---

## 2026-12-12: Lower AI cost per bidder, same results

- **Prompt cache for the long shared part** (`app/ai/llm.py`, `app/ai/match.py`,
  `app/ai/find_parts.py`). Only the short instructions were cached on Claude. The bid check
  sent all page notes (about 45,000 tokens on a 112-page bidder) at full price in every call.
  A text can now be marked `Text(..., cache=True)`: everything up to it is the same in the
  calls that follow. The Claude client puts its cache marker there, and repeat calls pay a
  tenth for it. The bid check's cached share went from 23% to 56% in the quality test; the
  saving is largest on long files. OpenAI caches a shared start by itself; nothing changes
  there.
- **Second reading on its own model** (`AI_MODEL_SECOND_READING`, `app/core/config.py`). A
  bidder's unsure fields used to be read again by `AI_MODEL_HARD` (Sonnet), which made that
  step half of a small bidder's cost. Empty = `AI_MODEL_HARD`, as before. Set to
  `claude-haiku-5-5` in `.env`. The tender notice is still read by `AI_MODEL_HARD`.
- Considered and not done:
  - Shorter notes for pages nobody asks about. Typed pages already get no AI notes, and the
    scanned ones (work orders, balance sheets, affidavits) are what the manual requirements
    are judged on. All page notes of a 112-page bid cost about $0.011.
  - Batch API: results could take hours.
  - Local OCR: poor on Marathi handwriting and stamps, and would save under 2 rupees a bidder.

Quality test (3 runs; 40/40 verdicts, 0 false MET, 0 false NOT_MET, no verdict changed):

| Setup | Second reading | Cost per bidder |
|---|---|---|
| Before | Sonnet 5.5 | $0.0126 |
| Cache only | Sonnet 5.5 | $0.0126 (sample files are short) |
| Cache + Haiku second reading | Haiku 5.5 | $0.0069 |

Tests: cache marker (`test_anthropic.py`, `test_match_cache.py`) and the new setting. Full suite
385 passed.

---

## 2026-12-12: Fewer needless "Needs review" on real bids

A real 112-page bid gave 4 Pass / 12 Needs review / 3 Fail. Every page was checked by hand:
most "Needs review" came from how the AI saw the pages, not from the bidder's papers. Three
general weaknesses were fixed, with no rule written for that bid:

- Typed pages lost their signatures and stamps (`app/ai/pages.py`, `app/ai/find_parts.py`). A
  typed page's notes were its text only, so a signed and stamped declaration looked unsigned.
  For labelling, a typed page that also has a picture (bigger than a line or dot) is now drawn
  too, and the AI writes only what the pictures show. That goes before the exact text as
  `[Seen on the page: ...]`.
- The page notes gave opinions ("the dates do not match") that the bid check then took as
  facts. The notes now describe and do not judge.
- The bid check (`app/ai/match.py`, `app/jobs/check_bid.py`):
  - The pages of one document are marked as one (`documents_of`), so a stamp-paper page and
    its text page are judged together.
  - A hard-to-read page is marked as such.
  - It judges what each requirement asks for: a flaw elsewhere is named, not a reason for
    review. Stamp paper or a fee of a higher value meets a lower one.
- "Some pages could not be read" now applies only to pages the AI never saw (`not_seen`,
  `all_pages_seen` in `app/services/bid_check.py`). Before, one faint balance sheet turned
  every missing paper into "Needs review" instead of Fail. Checks saved before this keep the
  old behaviour.

A pass that cites any hard-to-read page still goes to review, as before.

| | Pass | Needs review | Fail |
|---|---|---|---|
| Real bid, before | 4 | 12 | 3 |
| Real bid, after (2 runs) | 11 / 13 | 4 / 2 | 4 / 4 |

The new Fail is a missing bid-security receipt. Still in review: a licence whose validity is
handwritten, and a bid-capacity statement that is not in the file.

Quality test (Haiku 5.5 + Sonnet 5.5, 3 runs):
- 40/40 verdicts, 0 false MET, 0 false NOT_MET.
- Pages, documents and fields 41/41, 41/41, 40/40.
- $0.0126 per bidder; no verdict changed. Gate PASSED.

Tests: `tests/test_page_pictures.py` (8). Full suite 383 passed.

---

## 2026-12-12: Claude (Anthropic) as the AI provider

OpenAI shut down `gpt-5-mini` and `gpt-5` on 2026-12-11, and the OpenAI account had no credits
left, so the AI had stopped. The app now talks to Claude: `AI_PROVIDER=anthropic` with
`ANTHROPIC_API_KEY`. OpenAI stays available (`AI_PROVIDER=openai`). Nothing else changed: every
AI step goes through `LLMClient.complete_json`, and the Claude client keeps that contract.

- `AnthropicClient` (`app/ai/llm.py`): the same instructions, text and page pictures; the
  answer shape enforced by Claude's structured outputs (`output_config.format`); the
  instructions marked for prompt caching (repeat calls pay a tenth to a twentieth for them);
  `AI_REASONING_EFFORT` as Claude's effort (`minimal` -> `low`); on Claude Opus/Sonnet 5.5 a
  request Claude declines is handed to another Claude model by Anthropic (server-side
  fallback). A refusal, a cut-off or a non-JSON answer is an `LLMError`, as before. A page
  picture over Claude's 5 MB image limit is sent as a JPEG (none of ours come near it).
- Models: `claude-opus-5-5` for both readings unless `AI_MODEL` / `AI_MODEL_HARD` say otherwise
  (`app/core/config.py`, `DEFAULT_MODELS`). Prices for the cost reports in `app/ai/usage.py`.
- Claude has no flex tier: background jobs run at the normal price. And no speech-to-text:
  voice input still uses OpenAI, so it needs `OPENAI_API_KEY` too.
- The quality tests (`evaluate_pipeline`, `evaluate_samples`) run with either provider.
- Outside local/dev, Claude needs `AI_EXTERNAL_PROVIDER_APPROVED=true`, like OpenAI.
- `anthropic` SDK added (`pyproject.toml`, `requirements.txt`); the Docker images rebuilt.

Found and fixed on the way: with the AI on but its key missing, every page that asks for the
AI failed with a server error (OpenAI and Claude alike). Now the AI is simply off and the
reason is logged.

- Claude accepts at most 16 "X or null" fields in one answer shape; five of ours had more (four
  document types with value, page and quote per field, and the tender-notice criteria, 41).
  Over the limit, the Claude client sends text as plain text ("" = nothing) and pages as plain
  numbers (0 = no page), asks for that in the instructions, and turns "" and 0 back into null
  in the answer: the rest of the app gets the same shape as before. A test checks every answer
  shape of the app against the limit.
- `ANTHROPIC_WORKSPACE_ID`: for a key that is not tied to one workspace.

**Quality test, 3 runs, the same documents as the OpenAI baseline (`speed-check`):**

| Models (everyday / second reading) | Verdicts | False MET / NOT_MET | Documents, pages, key fields | Cost per bidder |
|---|---|---|---|---|
| gpt-5-mini / gpt-5 (before, flex) | 40/40 | 0 / 0 | 41/41, 41/41, 40/40 | $0.0099 |
| **claude-haiku-5-5 / claude-sonnet-5-5** | **40/40 every run** | 0 / 0 | 41/41, 41/41, 40/40 | **$0.0127** |
| claude-sonnet-5-5 / claude-sonnet-5-5 | 40/40 (39 in one run) | 0 / 0 | 41/41, 41/41, 40/40 | $0.1024 |

Both passed the gate. Haiku + Sonnet: the same results as before at about the same cost.

| File | Change |
|---|---|
| `backend/app/ai/llm.py` | `AnthropicClient` (with the null-limit stand-ins); `make_client`; a missing key = AI off. |
| `backend/app/core/config.py` | `anthropic` provider, `ANTHROPIC_API_KEY`, default models per provider. |
| `backend/app/ai/usage.py` | Claude prices (and the current OpenAI ones). |
| `backend/app/ai/evaluate_pipeline.py`, `evaluate_samples.py`, `app/jobs/speed_test.py` | Either provider. |
| `backend/pyproject.toml`, `backend/requirements.txt` | `anthropic` SDK. |
| `.env.example`, `README.md` | Claude settings. |
| `backend/tests/test_anthropic.py` | New: the request sent, fallback, usage, refusals, image limit, no key, settings, prices, the null limit. |

---

## 2026-12-11: Faster document processing, same AI results (speed plan steps 1-4)

The plan is `docs/speed-plan.pdf`. Only the steps that cannot change what the AI answers: the
same calls with the same pages, without the waiting around them. No frontend change.

**Measured** with the new speed test (`make speed-test`), the same test bids through the real
worker, upload to documents ready:

| Test bid | Before | After |
|---|---|---|
| 100 typed pages | 46.8 s | 33.5 s (-28%) |
| 100 scanned pages | 199.9 s | 70.1 s (-65%); a fresh bid, nothing cached: 70.4 s |
| 300 scanned pages | 356.2 s | 116.7 s (-67%) |

The same documents were found before and after; AI cost unchanged ($0.066 for a fresh 100-page
scan; before $0.064).

**Step 1, measure.** Every AI call is timed per step (`app/ai/usage.py`, "seconds" in
`jobs.result["ai_usage"]`; an "AI s" column in the quality test). `make ai-timing`
(`app/jobs/timing_report.py`): queue wait and run time per kind of job, and per bidder file
upload -> documents ready in stages. `make speed-test` (`app/jobs/speed_test.py`): one test bid
through the running worker, uploaded as the upload screen does it, with a check that every
document was found at its page; its data is removed afterwards (`--clean` for leftovers). Large
test bids: `tools/generate_samples.py --large N [--scan]` (B1's eight documents spread through N
pages of annexures; git-ignored).

What the measurements showed: AI calls take 3-19 s, and flex never made one wait. For a scanned
bid most of the time went into turning pages into pictures before and between the calls
(writing each PNG with `optimize=True` took 0.3-0.7 s a page), and reading jobs waited for one
of the 2 worker slots.

**Flex vs normal tier**, the same fresh 100-page scan: flex 70.4 s at $0.066, normal 79.0 s at
$0.129. Normal is not faster: flex stays.

**Step 2, no queue waits.** The worker runs 8 jobs at once instead of 2 (`WORKER_CONCURRENCY`,
docker-compose and `make worker`): a bidder's documents are read side by side. Each job keeps at
most 4 AI calls in flight, so at most 32 at once. A separate queue for document jobs was left
out: with 8 slots nothing else (a tender notice now and then) holds them up, and it would need a
second worker service.

**Step 3, quick flex fallback.** `ai_flex_timeout_seconds` 600 -> 90 (calls take at most 19 s,
so none is cut short; a busy flex tier costs at most 90 s, not 10 minutes).

**Step 4, pages drawn faster.** PNG written without `optimize=True`: the same pixels (PNG is
lossless) in a file 3-5% bigger, 3-4 times faster. And labelling starts as soon as the first 8
pages are drawn (`stream_pages` in `app/ai/pages.py`; `find_parts` takes pages as they come, in
the same batches as before). Drawing the pages once for both labelling and reading was left
out: after the PNG change a page takes about 0.1-0.3 s, and keeping every page picture in
storage would cost more than it saves. Drawing in several processes was not needed either.

Found and fixed on the way:
- A flex call that lost its connection failed the whole document (flex never retries, and only
  "busy" and "timeout" went to the normal tier). Seen once with 8 jobs at once; now a dropped
  connection or a server error also goes to the normal tier, which retries
  (`app/ai/llm.py`). Seen working in a later run.
- `find_parts` now waits for its questions to stop when a file breaks half way, instead of
  leaving them running.
- The same "read the pages, label them, keep the notes" code was in the find-parts job and the
  bid-check job; now one function, `read_notes` in `app/jobs/find_parts.py`.
- The sample generator drew scanned pages with a tiny fallback font on Windows (it only knew
  macOS and Linux font paths); it now uses Arial there. The committed samples are unchanged.
- Usage totals were rounded at every addition (errors add up over many jobs); now only each
  call's seconds are rounded.

**Quality.** Full suite 353 passed. The 3-run quality test failed its gate on one point: B5's
bid capacity statement (page 9) was labelled "works in hand" in 2 of 3 runs, so C5 was UNCLEAR
instead of NOT_MET (and its two fields unread); no false MET or NOT_MET. B5 alone, 5 runs each:
**the old code makes the same mistake (1 of 5), the new code did not (0 of 5)**, so it is an
existing random slip on an ambiguous page (the statement has a table of works in hand), not
caused by these steps. Not fixed here: the fix is a labelling prompt change, which changes AI
answers.

Still open: only the first 200 pages of a file are labelled (`ai_tender_max_pages`); in the
300-page test bid the certificates on pages 231 and 264 were not found, before and after.

| File | Change |
|---|---|
| `backend/app/ai/pages.py` | PNG without optimize; `stream_pages`; `Seen` (set_aside page by page). |
| `backend/app/ai/find_parts.py` | Takes pages as they come; `Found.read`; stops its questions if the file breaks. |
| `backend/app/jobs/find_parts.py` | `read_notes` (shared), streamed pages. |
| `backend/app/jobs/check_bid.py` | Uses `read_notes`. |
| `backend/app/ai/llm.py` | Flex falls back on connection and server errors too. |
| `backend/app/ai/usage.py` | Seconds per call, step and model. |
| `backend/app/ai/evaluate_pipeline.py` | Streams pages like production; "AI s" column. |
| `backend/app/jobs/timing_report.py` | New: `make ai-timing`. |
| `backend/app/jobs/speed_test.py` | New: `make speed-test`. |
| `backend/app/core/config.py`, `.env.example` | Flex timeout 90 s; `WORKER_CONCURRENCY`. |
| `docker-compose.yml`, `Makefile` | 8 worker slots (setting); `ai-timing`, `speed-test`. |
| `tools/generate_samples.py`, `.gitignore` | `--large N [--scan]` test bids (git-ignored); Windows font. |
| `backend/tests/test_stream_pages.py` | New: streamed pages equal read pages; labelling starts early; a broken file stops cleanly. |
| `backend/tests/test_speed_timing.py` | New: call seconds; job and file timings; split check; pixels kept. |
| `backend/tests/test_flex.py` | Connection and server errors fall back to the normal tier. |

---

## 2026-12-11: The AI's second opinion checks the rule's figures instead of redoing the sums; the quality test runs 3 times

**The bug**: when a rule passed a bidder, the AI's second opinion in the bid check could still
turn the MET into UNCLEAR by getting the arithmetic wrong. In the quality test it read "Rs.
80,00,000" as 8,00,000 (B4, average turnover) and called Rs. 42,00,000 below a Rs. 40,36,350 limit
(B5, two similar works): one or two needless UNCLEARs in most runs, and a gate that failed at
random. The document text was clear in both cases; it was Indian digit grouping and comparing.

**Fix** (`app/services/bid_check.py`):
- `plain_amounts`: amounts in the limits are also written as plain numbers, "Rs. 67,27,250
  (6727250)".
- `requirements_for`: before the AI is asked, the rules are run on the bidder's facts (as the
  evaluation does after). Where a rule passes, the AI is told the rule's result with its figures
  and asked to check that the pages show these figures and that nothing else fails (another
  company, a date, the kind of work), and not to redo the arithmetic. Only for a pass: it is the
  only answer the AI's opinion can change. It still catches a misread figure, a stranger's name,
  an expired paper or work that is not similar.
- The bid-check job and the quality test both use `requirements_for`, so the test measures what
  production does.

**The quality test runs 3 times** (`--repeat`, default 3; `REPEAT=1` in make for one run). Each
verdict is the most common across runs and the report shows the unstable ones ("runs: MET,
UNCLEAR, MET"). Kept strict: a false MET or false NOT_MET in any run fails the gate; pages,
documents and fields are the worst run's; cost is per run (comparable with older saved runs).

**Result**: 3 runs, **each 40/40 verdicts**, no needless UNCLEAR, gate PASSED against
`long-docs`, no verdict changed. Cost $0.0485 per run (was $0.0462): the longer bid-check prompt
and the uncertain-field re-read.

Found and fixed on the way: repeated runs in separate event loops failed ("Event loop is
closed": the AI client is bound to its first loop); they now share one. The pipeline test
imported `EXPECTED` through the wrong module (mypy); now from `evaluate_samples`.

| File | Change |
|---|---|
| `backend/app/services/bid_check.py` | `plain_amounts`, `CHECKED_BY_CODE`, `requirements_for`; `requirement_for(passed=)`. |
| `backend/app/jobs/check_bid.py` | Reads the bidder's facts first and uses `requirements_for`. |
| `backend/app/ai/evaluate_pipeline.py` | Uses `requirements_for`; `--repeat`, `combine`, `_mean_usage`, per-run lines in the report. |
| `Makefile`, `README.md` | `REPEAT=`; what 3 runs mean. |
| `backend/tests/test_second_opinion_figures.py` | New: plain amounts; a passing rule's result is given to the AI; not for a failing rule, missing facts or a criterion without a rule. |
| `backend/tests/test_evaluate_pipeline.py` | New: one slip decides nothing; a false verdict in any run fails; worst split counts; cost per run; one run unchanged. |

---

## 2026-12-10: Only uncertain fields are read again by the stronger model, on their pages; on by default

Step 2.5 of `docs/ai-recommended-changes.pdf`. With `AI_READ_TWICE` (off until now), one
low-confidence field made gpt-5 read the **whole document, every field** again, also when the
field was simply missing (no value, confidence 0).

**Change** (`recheck` in `app/ai/extract.py`): gpt-5 reads again only the fields the first
reading found but was unsure of, and only on the pages where it found them, with a schema of
just those fields. Its answer replaces the first when it has a value and is at least as sure;
otherwise the first stands and the field stays flagged. A field with no value is not read again
(there is no page to point at; it becomes UNCLEAR and the officer checks it). If the call fails
the first reading stands (before, a failed second reading failed the whole document). The call
is counted as its own step, `recheck`, so its cost shows in `make ai-usage` and the quality test.

**On by default** (`AI_READ_TWICE=true`; `false` turns it off). Measured on the 5 sample bids:
1 of 41 documents had an unsure field with a value (a B4 work completion certificate: value and
date); one recheck call, about $0.004 (total $0.0500, was $0.0462). Key fields 40/40 with and
without. The samples have almost nothing hard to read, so they show the cost bound rather than
a gain; the gain is on hard scans and long documents, where gpt-5 now reads 1-2 pages instead of
all of them. The quality gate that run reported FAILED only for B5 C4, the known random slip of
the AI's second opinion in the bid check (rules alone: MET), not a reading.

Turning it on changes the reading key (it includes the hard model), so files read before are
read once more, not reused.

| File | Change |
|---|---|
| `backend/app/ai/extract.py` | `recheck`; `extract_fields(schema_name=)`; the whole-document second reading removed. |
| `backend/app/ai/usage.py` | `recheck_*` calls counted as the `recheck` step. |
| `backend/app/core/config.py`, `.env.example` | `ai_read_twice` on by default, documented. |
| `backend/tests/test_recheck.py` | New: only the unsure field, only its page; a worse answer does not replace; no re-read without a value or doubt; a failed call keeps the first reading; its own cost step. |
| `backend/tests/test_ai.py` | The retry test answers the new re-read call. |

---

## 2026-12-10: A long document is read where its facts are, not only its first 8 pages

Step 2.4 of `docs/ai-recommended-changes.pdf`. A document is read for its fields with at most
`AI_MAX_PAGES` (8) pages. A longer one (a CA turnover certificate with its notes and annexures,
a bid capacity statement with a long list of works) had only its first 8 pages read: facts on
page 9 or later were lost.

**Measured** with the real AI: a synthetic 12-page CA certificate, covering letter on page 1,
notes to the accounts (full of other figures) on pages 2-10, the year-wise turnover on page 11,
signature, UDIN and date on page 12. Reading pages 1-8 found **0 of 3** turnover years and no
UDIN, in 6 of 6 runs (typed and scanned). Reading the chosen pages (1-6, 11, 12) found **3 of 3
and the UDIN in 6 of 6**: the same 8 pages per call, so the same cost.

**Change**: a short document is read as before. For a longer one the pages read are the first
(heading, holder) and the last (signature, date), then the pages with most of the words that
mark its type's facts, ties to the earlier page. Pages are judged by the file's page notes from
find_parts (they describe scans too) or, before those exist, the text layer (no page is drawn
for this). The words are the type's field names plus its new optional `page_words` in
`domain/document_types.yaml` (how papers word the facts: "financial year", "receipts", "works in
hand"); set for the turnover certificate, work completion certificate and bid capacity statement.
A scan with no notes yet falls back to its first pages and its last page.

A fact's page is now mapped back only if that page was sent (the pages read have gaps); before,
any number up to the count of pages was accepted. The quality test reads parts with the same
code (`pages_to_read`), so it keeps measuring what production does. It passed, 40/40 verdicts,
with the same tokens for extraction (its documents are one page each).

| File | Change |
|---|---|
| `backend/app/ai/pages.py` | `page_texts`, `choose_pages`, `pages_to_read`; `read_pages(only=...)`. |
| `backend/app/ai/doc_types.py` | `DocType.page_words` and `wanted_words()`. |
| `domain/document_types.yaml` | `page_words` for three types, and what the key means. |
| `backend/app/jobs/extract_document.py` | Chooses the pages of a long PDF with its file's current page notes; maps fact pages by the pages sent. |
| `backend/app/ai/evaluate_pipeline.py` | `read_part` does the same, with find_parts' notes. |
| `backend/tests/test_long_documents.py` | New: page choice rules, whole words, a type's words, `read_pages(only=)`, and the job reading a 10-page part where its notes say the facts are, with fact pages mapped across the gaps. |

---

## 2026-12-10: A document is no longer cut in two at a batch edge or at its annexure

Step 2.3 of `docs/ai-recommended-changes.pdf`, and a second weakness the same probe found.
`find_parts` labels a bidder's pages 8 at a time, 4 batches at once.

**Measured** with the real AI (synthetic 9-page bids; 5 runs each, typed and scanned):
- At a batch edge (page 8 | 9) the first page of a batch is labelled without its page before:
  a work completion or CA turnover certificate that continues there was cut in two in 20 of 20.
- Inside a batch, a certificate's annexure with its own heading ("Annexure A", a year-wise
  table) was usually labelled `technical_other`, so it became a separate document: right 3 of 10.
- Separate documents were always kept apart.

**Change**: the batches still run at the same time. Afterwards the AI is asked one short
question about every page that may wrongly start a new document: one with the same type as the
page before that was called a first page, or one called `technical_other` right after a document
of a known type. It gets the page before as text (type, title, notes; a typed page's own text;
no picture) and this page: does it continue that document? If so the page takes that
document's type, and so do the untitled `technical_other` pages after it. Every question is
decided on the first labels, not on each other's answers. A failed question keeps the first
answer. Pages whose type changes for a known type, or a known type after "other", are not asked.

**Result**, 8 cases x 2 positions x typed/scanned, 5 runs each: **79 of 80** right (the one miss
an annexure on a scan). Continuing certificate 20/20, annexure 19/20 (was 3/20), two separate
certificates 20/20, a balance sheet after a turnover certificate kept separate 20/20. The
end-to-end quality test passed: 41/41 documents exact, one extra question on the 5 sample bids,
cost $0.0451 (was $0.0456; run-to-run noise). Saved readings of the same file are not reused
across this change (the reading key covers `find_parts.py`).

**Cost**: one call with one page per question. A long run of separate same-type documents
(say 10 work completion certificates in a row) asks 9 questions.

| File | Change |
|---|---|
| `backend/app/ai/find_parts.py` | `BOUNDARY` question; `_check_boundary` for every page sent but the first, on a snapshot of the first labels; `_carry_on` for the pages after a joined one. |
| `backend/app/ai/usage.py` | `check_document_boundary` counted under the `find_parts` step. |
| `backend/tests/test_batch_boundary.py` | New: kept whole across the edge; kept apart when new; no question where nothing is decided; annexure called "other" joins (with the page after it) or stays separate; a failed question keeps the answer; cost under find_parts. |
| `backend/tests/test_own_text.py` | Counts only the page-labelling calls, not the new question. |

---

## 2026-12-10: The checklist's values come from the full reading of the tender papers

Step 1.5 of `docs/ai-recommended-changes.pdf` (done after 2.2). The tender notice was read by
the AI up to three times: **Requirements** (all papers, every figure checked against its page),
the draft checklist (the notice again, for the class, fees, EMD and similar-work figures) and
**Read criteria from NIT**. The draft checklist now takes its values from the Requirements
reading when one has finished and the tender papers have not changed since: no second reading.

- The values carry over with the page, quote and file they came from. A value whose quote was
  read from a picture (so code could not compare it with the page) gets confidence 0.7, a
  checked one 0.95.
- **Never fewer values than before.** If the reading lacks one of the values every notice states
  (registration class, tender fee, EMD), the notice is read as before and fills only the gaps.
  Measured with the real AI on the sample tender, 3 runs each: where the reading found a value it
  was the same as the notice reading's; it missed the fee and EMD in 1 run of 3, which this
  fallback covers.
- An out-of-date reading (a file added after it) is not used.
- The saving applies when the officer reads the requirements before making the checklist; in the
  other order nothing changes. **Read criteria from NIT** stays a separate reading: it is an
  explicit officer action that replaces the criteria and asks for the template's own figures.

| File | Change |
|---|---|
| `backend/app/services/checklist_starter.py` | `notice_from_reading`, `is_complete`, `combined`, `ESSENTIAL`; each value keeps its own file in `nit_evidence`. |
| `backend/app/services/requirements.py` | `current_reading`: the latest finished, still current reading. |
| `backend/app/api/routes/criteria.py` | `prepare_checklist` uses the reading, and reads the notice only for missing values. |
| `backend/tests/test_one_reading.py` | New: values taken over; no AI call with a complete reading; a gap filled from the notice; an out-of-date reading ignored. |

---

## 2026-12-10: The AI's quoted proof is checked against a typed page's real text

Step 2.2 of `docs/ai-recommended-changes.pdf`. The bid check accepts a MET only if the words the
AI quotes as proof are found on the page it names (`_proves` in `app/ai/match.py`). They were
looked for in the page's **notes**, which the AI itself had written: if the AI misread a figure
in its notes and quoted that, the proof check passed it.

**No code change was needed**: since step 2.1 the notes of a typed page are the page's own
text, so the quote is now checked against what the page really says. This entry adds the test
that keeps it so.

What remains, by design:
- **Scanned pages** have no text but the AI's notes; a misread there still passes the proof
  check. Only better reading (OCR, step 2.x/3.x) can close that.
- A typed page's notes hold its first 4,000 characters (a dense page is about 3,500). A quote
  from beyond that is not found and the answer becomes doubtful: never a false MET.

| File | Change |
|---|---|
| `backend/tests/test_own_text.py` | New test: the AI misreads Rs. 58,00,000 as Rs. 85,00,000 and quotes it. On a typed page the quote is refused (doubtful) and the real words pass; with AI notes only (a scan, or before 2.1) the misread passes. |

---

## 2026-12-10: A typed page's own text is kept as its notes

Step 2.1 of `docs/ai-recommended-changes.pdf` (step 1.5, reading the tender papers once, is
skipped for now: it is a redesign, and the AI test does not cover reading the NIT yet).

When a bidder's file is split (`find_parts`), the AI wrote notes of up to 120 words for every
page, typed pages included. Those notes are what the bid check compares and quotes. For a
typed page this paid for output tokens (8 times the price of input) to get a summary that can
drop or change details. Now a page whose text layer is **its own typed text** keeps that text
(up to 4,000 characters) as its notes, and the AI writes notes only for the other pages
(scans, garbled Marathi). The AI still sees every page and gives every label.

- "Own typed text" is strict: at least 50 characters, not garbled, and **no picture covering
  half the page or more** under it (a scan with a hidden OCR layer has one, and OCR text can be
  wrong). New `Page.own_text`, set by `read_pages`. Each note says where it came from
  (`"from": "page text"` or `"AI"`).
- The question stays identical in every call (cacheable); a short line after it names the
  pages that need notes.

**A mistake found and fixed on the way.** The first wording, "Pages needing notes: none",
made the AI label a page that was alone in its batch as blank (bidder B5's bid capacity
statement, 5 of 5 runs). The line now says "Leave notes empty for every page below. Empty
notes say nothing about a page: label every page by what it shows..."; after that, the same
page was right 5 of 5 times.

Real AI, all 5 synthetic bidders, normal tier, against the run before this change:

| | Before | After |
|---|---|---|
| Verdicts right | 40/40 | 40/40 |
| Pages labelled / documents exact | 41/41 | 41/41 |
| find_parts output tokens | 7,710 | 4,071 (-47%) |
| Estimated cost (5 bidders) | $0.1026 | $0.0920-0.0973 |

38 of the 41 sample pages are typed, so the samples show the most it can save; real bids,
mostly scanned, save less. Matching now gets the real words of typed pages, so its proof is
checked against the page itself, not a summary.

On noise: one of three full runs missed bidder B4's borderline "statement of existing
commitments and bid capacity" (labelled works in hand) and B5's known similar-work arithmetic
slip. Splitting B4 alone 15 times: 14 right with this change, 15 without; within the AI's
usual variation. A single run is a noisy gate: running it two or three times before a
decision would be fairer.

| File | Change |
|---|---|
| `backend/app/ai/pages.py` | `Page.own_text`; `_scanned()` (a page-sized picture under the text). |
| `backend/app/ai/find_parts.py` | Typed pages keep their own text as notes; the AI is told which pages need notes. |
| `backend/tests/test_own_text.py` | **New.** Typed, scanned and OCR-over-scan pages; own text kept (and capped), AI notes for the rest; the question is the same in every call; empty notes are not a blank page. |
| `backend/tests/test_bid_check.py` | The scripted proof quotes words really on the page (notes of a typed page are now its text). |
| `samples/eval-runs/own-text.json` | The run after this change. |

---

## 2026-12-10: Background jobs use OpenAI's cheaper flex tier

Step 1.4 of `docs/ai-recommended-changes.pdf`. OpenAI's flex tier runs the same model and
gives the same kind of answers at about half the price, but may be slower or briefly
unavailable. Nobody waits for background jobs (reading files, splitting them, the bid check),
so they now use it. First confirmed on this account: a `gpt-5-mini` request with
`service_tier="flex"` was served as flex.

- **Background jobs only.** The worker's client (`get_background_llm()`) asks for flex; every
  request an officer waits for (`get_llm()`: drafting, speech to text, the judgement during an
  evaluation) stays on the normal tier.
- **Never fails because of flex.** Flex busy (429) or slower than `AI_FLEX_TIMEOUT_SECONDS`
  (600): the same call is repeated at once on the normal tier (logged as "flex tier
  unavailable"). Other errors (a bad request) are raised as before, not retried.
- **Recorded.** Each call keeps the tier it was served on; the cost record counts flex calls
  under "`<model>` (flex)" and prices them at half. The log line shows `tier=`.
- `AI_FLEX=false` switches it off. Inside `llm.py` only, since other providers (Azure) price
  differently.

Real AI, all 5 synthetic bidders (`make ai-eval-pipeline` with the new `--flex`):

| | Normal tier | Flex |
|---|---|---|
| Estimated cost | $0.1026 | **$0.0535 (-48%)** |
| Time per bidder | 52-69 s | 38-47 s |
| Verdicts right | 40/40 | 39/40 |

The one miss (B5 C4, similar work: the AI wrote that Rs. 42,00,000 is below the 30% limit of
Rs. 40,36,350) is the AI's random slip, not flex: bidder B5 again three times on each tier gave
C4 right 3/3 on flex and 2/3 on the normal tier. The rules had it right (MET); the AI's second
opinion made it UNCLEAR. Worth a later look: on amounts, the AI's second opinion is sometimes
wrong where the rules are right (2 of 7 runs of B5 here).

| File | Change |
|---|---|
| `backend/app/ai/llm.py` | `OpenAIClient(flex=...)`: flex with fallback to the normal tier; `LLMResult.service_tier`; new `get_background_llm()`. |
| `backend/app/worker/tasks.py` | Jobs get `get_background_llm()`. |
| `backend/app/core/config.py`, `.env.example` | `AI_FLEX` (default true), `AI_FLEX_TIMEOUT_SECONDS` (600). |
| `backend/app/ai/usage.py` | Flex calls counted apart and priced at half. |
| `backend/app/ai/evaluate_pipeline.py` | `--flex`: run the test as background jobs run. |
| `backend/tests/test_flex.py` | **New.** Flex asked for and recorded; busy or slow flex falls back; a bad request is not hidden; no tier sent without flex; only background jobs use flex; half price. |
| `samples/eval-runs/flex.json` | The flex run. |

---

## 2026-12-10: Blank pages and exact copies are not sent to the AI

Step 1.3 of `docs/ai-recommended-changes.pdf`. When a bidder's file is split into documents
(`find_parts`, used by the `document.find_parts` and `bid.check` jobs), every page was sent as
a high-detail picture or text, including blank separator sheets and pages put into the file
twice. Now code finds them first, labels them itself and sends only the rest.

Both checks are deliberately strict (the reverted 4 December attempt matched pages that "look
similar"; this does not):
- **Blank**: no text at all **and** at most 0.01% dark pixels, a 4% border left out (scanner
  shadows). Measured: an empty page 0%, a dot 0.0004%, a page number alone ("- 5 -") 0.007%:
  blank. One word ("Index") 0.023%, "ANNEXURE - III" 0.062%, the blurry unreadable scan of
  bidder B4 0.56%: sent. A blank page gets the label the AI gives one (`blank_or_separator`),
  which ends a document, and the note "Blank page (found by code; not sent to the AI)".
- **Copy**: exactly the same text, or a byte-identical picture, as an earlier page. Two scans
  of one paper always differ, so only a page put into the file twice is found. It gets its
  original's label and notes ("Exactly the same page as page N"), so the bid check can still
  quote it; a copy right after its original continues that document instead of starting
  another. If the original could not be read, the copy is unread too.

Real AI, bidder B1's files merged with a blank sheet and a repeated GST certificate added
(10 pages): before, 10 pages in 2 calls; after, 8 pages in 1 call, and **the same 9 documents
found**. Saves in proportion to blank and repeated pages; none of the 41 sample pages is
either, so `make ai-eval-pipeline` is unchanged.

| File | Change |
|---|---|
| `backend/app/ai/pages.py` | New `ink_share()`, `is_blank()` and `set_aside()`. |
| `backend/app/ai/find_parts.py` | Sends only the pages not set aside; labels the others (`_label_set_aside`). |
| `backend/tests/test_skip_pages.py` | **New.** What counts as blank (a scan never does), only exact copies, blank pages end a document, copies take their original's label and notes, a copy of an unread page is unread, a file of blank pages makes no call. |
| `backend/tests/test_document_parts.py` | Its test files repeated the NIT's 2 pages, which are now exact copies; they are made of 40 distinct typed pages instead. |

---

## 2026-12-10: Two failing tests fixed (one app bug, one expired date)

The whole test suite passes again (290 tests).

1. **Reading criteria from the NIT asked the setting, not the AI it was given.**
   `POST /tenders/{id}/criteria/from-nit` refused with 409 when `AI_PROVIDER` said `disabled`,
   instead of using the AI dependency (`get_llm`) like the other AI endpoints. In production
   nothing changes (`get_llm` is None exactly when AI is disabled), but tests could not switch
   AI on for it, so `test_reading_the_nit_sets_the_criteria` failed whenever `.env` had AI off.
   Both NIT tests now switch AI on and off through the `ai` fixture; the "locked tender" check
   now runs with AI on, so it really checks the lock (before, AI off would also have given 409).
2. **`test_values_are_checked_never_filled` expired on 10 Dec 2026.** Its tender closes on
   10 Dec 2026, 13:00, and the check warns about a bid end in the past using the real clock.
   The dates stay fixed (other tests look for them in the generated documents); the checks in
   this test now pass a fixed "now" (1 Dec 2026), so it never expires. A new check covers the
   warning itself: after the bid end, the officer is told.

| File | Change |
|---|---|
| `backend/app/api/routes/criteria.py` | `criteria_from_nit` uses the injected AI client (`LLMDep`) instead of the `AI_PROVIDER` setting. |
| `backend/tests/test_feature_a.py` | The two NIT tests set AI on or off through the `ai` fixture, not the environment. |
| `backend/tests/test_tender_drafts.py` | A fixed "now" for the date checks, plus a test of the past bid end warning. |

---

## 2026-12-10: The same file is read by the AI only once

Step 1.2 of `docs/ai-recommended-changes.pdf`. The same file often arrives more than once: a
bidder's pre-check and then the official bid, a re-upload, a licence sent with every tender, a
shortfall reply that repeats a document. Each copy was read, and paid for, again.

Now, before the AI reads a file, the job looks for another document with **the same bytes**
(`sha256`) that was already read **in exactly the same way**, and copies that reading. "The
same way" is a reading key: a hash of everything the reading depends on: the file, the page
range, the type label (and whether it was set by the officer), the model, reasoning effort,
page limits, the second-model setting, the document types (`domain/document_types.yaml`) and
the source of the AI reading code (`app/services/reuse.py` `READING_CODE`). If any of them
changes, the file is read again, so a copied reading is what a new reading would give, apart
from the AI's own randomness. Any edit to the reading code, even a comment, only costs a
re-read.

Three readings are reused:
- **facts** (`document.extract` job): `extracted` is copied, with `reused_from` naming the
  source document;
- **page notes and split** (`document.find_parts` job): `page_notes` now also keeps the
  documents found, so a copy can split the file without the AI;
- **page notes for the bid check** (`bid.check`), which read files without notes.

Only the AI's reading is copied, never what an officer reviewed or confirmed
(`reviewed_facts`, the officer's type). The reading comes from the file's bytes alone, so the
copy shows nothing the file itself does not, even across tenders.

Readings made before this change carry no key, so they are not reused; from now on every
reading is. A copy costs nothing: no AI call, so no `ai_usage` on the job; its result says
`reused_from`.

| File | Change |
|---|---|
| `backend/app/services/reuse.py` | **New.** Reading keys and the look-up of the same file read before. |
| `backend/app/jobs/extract_document.py` | Reuses facts before reading; keeps the key with every new reading. |
| `backend/app/jobs/find_parts.py`, `backend/app/jobs/check_bid.py` | Reuse page notes before reading; keep the key. |
| `backend/app/ai/find_parts.py` | `page_notes()` also keeps the documents found and unlabelled pages; `found_again()` rebuilds them. |
| `backend/app/models/tender.py` | `documents.sha256` is indexed. |
| `backend/migrations/versions/20261210_7c4e2a9b1d35_index_documents_sha256.py` | **New.** The index. |
| `backend/tests/test_reuse.py` | **New.** The same file is read once; reviewed facts are not copied; a different label is read again; the key follows every input; page notes are reused. |

---

## 2026-12-10: The bid check's comparison is served from the prompt cache

Step 1.1 of `docs/ai-recommended-changes.pdf`. The cost record (step 0.2) showed that the bid
check's comparison (`match_requirements`) got **no cached input at all**, though every batch
sends the same long notes of every page. OpenAI caches only an identical *start* of a request,
at least 1,024 tokens, and charges it at a tenth. Two things prevented it:

1. **Each batch had its own answer schema** (the keys of its 6 requirements). OpenAI puts the
   schema at the very start of the prompt, so every call differed from its first token.
   Now all batches use one schema with every requirement's key; the batch's list in the text
   says which to answer, and answers for other keys are still ignored, as before.
2. **All batches were sent at the same moment**, so none could use a cache another was still
   writing. Now the first batch goes alone; the others follow together once it is done.

Measured with the real AI on an 80-page bid (16 requirements, 3 batches, fresh text):

| | Before | After |
|---|---|---|
| Input tokens | 35,417 | 36,152 |
| Served from cache | 0 (0%) | **22,016 (61%)** |
| Est. cost of the comparison | $0.0144 | **$0.0098 (-32%)** |

61% is close to the most possible with 3 batches (the first always pays in full). With more
requirements (more batches) the share rises: 6 batches would be about 80%. The price: one extra
round of waiting (the first batch alone, a few seconds) in a background job.

The synthetic bidders (8 pages) are too small to show it: their shared part is right at the
1,024-token minimum (B1 cached 1,536 tokens, the others none). `make ai-eval-pipeline` against
the previous run: 40/40 verdicts, no verdict changed, quality gate passed
(`samples/eval-runs/cache-warmup.json`).

| File | Change |
|---|---|
| `backend/app/ai/match.py` | One schema for all batches; the first batch is sent alone. |
| `backend/tests/test_match_cache.py` | **New.** Same schema and same start in every call; the first call ends before the others start; an answer for another batch is ignored; a failed first batch does not stop the others; all failing raises. |

---

## 2026-12-10: AI cost record per job (`make ai-usage`)

Step 0.2 of `docs/ai-recommended-changes.pdf`. Until now the cost of the AI was only in the
logs, without cached or reasoning tokens, and the most expensive step (find_parts, inside the
bid check) was not counted anywhere. Every saving in the plan needs these numbers first.

- **Every AI call a background job makes is counted**: calls, input tokens, the cached part of
  the input, output tokens and the reasoning part of the output, per pipeline step
  (find_parts, extract, similar_work, match) and per model. The totals are kept in the job's
  result (`jobs.result["ai_usage"]`), **also when the job fails**, since a failed job may have
  paid for calls. No new table and no migration. Only counts and model names are kept: never a
  prompt, an answer or a bidder's words.
- **`make ai-usage`** (`DAYS=7`, default 30) adds them up per job kind, per step and per
  tender (found from the job's tender, bid or file), with the share of input that was cached
  and an estimated price. Prices are in one place, `app/ai/usage.py`, and are never stored:
  only tokens are, so a price change re-prices old jobs too.
- The AI client now reads OpenAI's cached and reasoning token counts, and logs them.
- `make ai-eval-pipeline` uses the same counter and prices, so its cost now charges cached
  input at the cached rate and shows cached and reasoning tokens per step.

First real numbers (bidder B1, one run):

| Step | Calls | Input | Cached | Output | Reasoning | Est. USD |
|---|---|---|---|---|---|---|
| extract | 8 | 8,117 | 30% | 3,831 | 1,280 | $0.0091 |
| find_parts | 1 | 4,610 | 97% | 1,335 | 128 | $0.0028 |
| match | 3 | 5,188 | **0%** | 3,083 | 1,536 | $0.0075 |
| similar_work | 1 | 177 | 0% | 73 | 0 | $0.0002 |

What they already show: the bid check's matching gets **no cache at all** (step 1.1 of the plan,
warming the cache, targets exactly this), and half of its output is reasoning. find_parts'
97% is only because the same file had been sent minutes before; a new bid starts uncached.

Not counted yet: AI calls made during a web request instead of a job (reading the tender
notice for the checklist, the similar-work judgement when an evaluation runs, tender drafting,
speech to text). They are still only in the API logs ("llm call ...").

| File | Change |
|---|---|
| `backend/app/ai/usage.py` | **New.** `UsageMeter` (wraps the AI client and counts), steps, prices, `estimate()`. |
| `backend/app/ai/usage_report.py` | **New.** The `make ai-usage` report. |
| `backend/app/ai/llm.py` | `LLMResult` gains `cached_tokens` and `reasoning_tokens`, read from OpenAI's usage; logged. |
| `backend/app/jobs/runner.py` | Wraps each job's AI client in a `UsageMeter`; keeps `ai_usage` in the result, also on failure. |
| `backend/app/ai/evaluate_pipeline.py` | Uses `UsageMeter` and the shared prices instead of its own counter. |
| `backend/tests/test_usage.py` | **New.** Prices (cached rate), the meter per step and model, usage kept on success and on failure, none with AI off, the report's totals and its tender lookup. |
| `Makefile`, `README.md` | New `ai-usage` command. |

Full test suite: 277 pass; the same two tests as before fail, unrelated (see the entry below).

---

## 2026-12-10: The bid check tells the AI each criterion's limits (found by the new AI test)

The first run of `make ai-eval-pipeline` found a wrong verdict: bidder B4's average turnover
(Rs. 88,00,000) meets the required Rs. 67,27,250, but the result was UNCLEAR. In the bid check
the AI is told each rule criterion's description and formula, but never the figures: it saw
`estimated_cost * percent / 100` without the percent, compared the turnover with the **whole**
estimated cost and answered "not met", which turns a rule's MET into UNCLEAR. For the other
bidders it mostly answered "doubtful" on turnover: it could not judge it at all.

Now each requirement sent to the AI carries the criterion's limits for this tender, worked out
by the same code the officer's screen uses (`criteria/checks.py` thresholds), right after the
description so they are never cut off. For example C3: "Limits for this tender (estimated cost
Rs. 1,34,54,500): years: 3, min average turnover: Rs. 67,27,250". C4 gets the three works limits
and the look-back date, C5 the multiplier, N and required minimum, licences their validity date.

Result (5 synthetic bidders, real AI, compared with the kept baseline):

| | Before | After |
|---|---|---|
| Verdicts right | 39/40 (98%) | **40/40 (100%)** |
| AI's own answer on turnover (C3) right | 0/5 (4 doubtful, 1 wrong) | **5/5** |
| UNCLEAR | 2 | 1 (B4's unreadable certificate, as designed) |
| Estimated cost | $0.1094 | $0.1091 (unchanged) |

| File | Change |
|---|---|
| `backend/app/services/bid_check.py` | New `limits()` and `requirement_for()`: one criterion as the AI is asked about it, with its limits. |
| `backend/app/jobs/check_bid.py` | Uses `requirement_for()` instead of building the text itself. |
| `backend/app/services/evaluation.py` | New `checklist_tender_facts()` (the tender values of a confirmed checklist), used by `evaluate_bid` and the bid check. |
| `backend/app/ai/evaluate_pipeline.py` | Uses production's `requirement_for()`, so the test and the app send the same text. |
| `backend/tests/test_requirement_limits.py` | **New.** Limits in rupees and dates, placed before the formula, no figures for checks without limits or with bad params, length cap. |
| `samples/eval-runs/baseline.json`, `limits-fix.json` | The two kept runs (before and after). |

Full test suite: everything passes except two tests that fail with or without this change:
`test_reading_the_nit_sets_the_criteria` (fails when `.env` has `AI_PROVIDER=disabled`) and
`test_values_are_checked_never_filled` (its bid end, 2026-12-10 13:00, is now in the past).

---

## 2026-12-10: End-to-end AI quality test (`make ai-eval-pipeline`)

Step 0.1 of `docs/ai-recommended-changes.pdf`. The 4 December cost optimisation lowered the
results without anyone noticing, because `make ai-eval` only checks field extraction on single
files. This test checks what officers see, so every AI change can be measured before it ships.

What it does, for each synthetic bidder (B1-B5):
1. Merges the bidder's files into **one PDF**, as officers receive them, and records where each
   document landed (the golden page ranges).
2. Runs the **production code** on it: `find_parts` (split + page notes), `extract_document`
   per part, the similar-work judgement, `match_requirements` (bid.check) and `verify()` per
   criterion. Facts are built by production's own `_checked_facts`. Nothing is saved.
3. Scores it against `samples/expected/PWDE-2026-001.expected.yaml`: pages labelled, documents
   split exactly, key field values, the **verdict per criterion (C1-C8)** and the overall
   result. Each wrong verdict is a false MET, a false NOT_MET or a needless UNCLEAR. It also
   shows the rules' verdict without the AI's comparison, where the two differ.
4. Counts tokens per stage (find_parts, extract, similar_work, match) with an estimated price.

**Quality gate** (exit code 1 when it fails, so it can run in CI): no false MET and no false
NOT_MET; with `COMPARE`, also no verdict flipped between MET and NOT_MET, no rise in false
results or UNCLEAR, and verdict agreement not lower than the kept run.

```
make ai-eval-pipeline SAVE=baseline        # keep a run: samples/eval-runs/baseline.json
make ai-eval-pipeline COMPARE=baseline     # after a change: compare and apply the gate
make ai-eval-pipeline B="B4"               # one bidder
```

Needs `AI_PROVIDER=openai` and `OPENAI_API_KEY` (synthetic documents only). Prices in the
report are estimates; check them against OpenAI's price page. (Until step 0.2 every input
token was priced as uncached; the two runs kept on this day were made that way.)

| File | Change |
|---|---|
| `backend/app/ai/evaluate_pipeline.py` | **New.** The test: merge, pipeline, scoring, gate, report, kept runs. |
| `backend/tests/test_evaluate_pipeline.py` | **New.** Runs the whole test offline on B1 with a scripted AI: a perfect AI gets 8/8 and passes; a wrong turnover reading is caught as a false NOT_MET; plus the scoring and gate rules. |
| `Makefile` | New target `ai-eval-pipeline` (`B`, `SAVE`, `COMPARE`). |
| `README.md` | The new command in Everyday commands. |

Not covered yet: criteria read from the NIT (the template is used), and scanned real-world
bundles (separator pages, rotated or faint scans); add such bidders to the golden file to
cover them.

---

## 2026-12-10: Back to the old AI workflow (AI cost optimisation reverted)

The AI cost optimisation of 2026-12-04 (commit `ba3745d`: features A, B and F of
`docs/ai-cost-optimisation-and-architecture.pdf`, plus usage recording, OCR and saved readings)
made the evaluation results worse, so the AI workflow is back to how it was before it (commit
`2ff862c`, "Implemented old AI work flow"). This entry finishes that revert: `2ff862c` restored
the AI code but left the two database tables and their models behind, unused.

The AI now works as before: `find_parts` reads every page as an image and writes notes,
`document.extract` reads each document's fields, and `bid.check` sends every criterion (rule
criteria included) to the AI, 6 per request. No usage table, flex tier, OCR or focused matching;
the settings `AI_FOCUSED_MATCHING`, `AI_MODEL_TRIAGE`, `AI_SERVICE_TIER`,
`AI_FLEX_TIMEOUT_SECONDS`, `AI_OCR` and `AI_OCR_MIN_CONFIDENCE` no longer exist (an old `.env`
that still has them is fine: unknown settings are ignored).

### Database (PostgreSQL, database `mahatender`)

| Table | Change |
|---|---|
| `llm_usage` | **Dropped.** Was empty. |
| `document_facts` | **Dropped.** Was empty. |

Migration `5f3a1c8e2d47` drops them. The migrations that created them (`3e7a9c51b2d6`,
`8c2f4d6a9e13`) stay, because databases have already applied them; downgrading
`5f3a1c8e2d47` recreates both tables empty. **Every machine needs `alembic upgrade head`.**

### Backend

| File | Change |
|---|---|
| `backend/app/models/system.py` | `LlmUsage` removed (file as before 2026-12-04). |
| `backend/app/models/document_facts.py` | **Deleted** (`DocumentFacts`). |
| `backend/app/models/__init__.py` | No longer exports `LlmUsage` and `DocumentFacts`. |
| `backend/migrations/versions/20261210_5f3a1c8e2d47_drop_ai_optimisation_tables.py` | **New.** Drops both tables. |

Kept on purpose: the shortfall, region, email and generated-tender changes that arrived in the
same commit, and the plan `docs/ai-cost-optimisation-and-architecture.pdf` for a later, step by
step retry. Upgrade, downgrade and upgrade again tested; `alembic check` finds models and
database in step; full test suite run.

---

## 2026-12-09: No more "hydration mismatch" warning from browser extensions

The dev error "A tree hydrated but some attributes ... didn't match" came from a browser
extension (autofill / password manager) that adds `fdprocessedid` to every button, input and
list before React loads. Not a bug in the app. React is now told to ignore attribute
differences on those elements (`suppressHydrationWarning`).

| File | Change |
|---|---|
| `frontend/src/components/ui/button.tsx`, `ui/input.tsx`, `ui/textarea.tsx` | `suppressHydrationWarning` on the element. |
| 29 other components and pages | The same on each plain `<button>`, `<input>`, `<select>` and `<textarea>` (50 tags; hidden inputs left alone). |

Only attribute differences on those exact elements are ignored; everything else is still
checked. Type-check and lint only.

## 2026-12-08: Search and status filter for a tender's bidders

Opening a tender (Technical Evaluation) now shows, above its bidders, one row: a short search
box (company name or bid ID), a Status list beside it naming every bidder status with its count
(All, Upload, Checking, Checklist, Verify again, Results, Qualified, Disqualified, Clarification,
Shortfall, Withdrawn), Clear, and "Showing n of N bidders". Filtering runs in the browser, so it
is instant. No backend or database change.

| File | Change |
|---|---|
| `frontend/src/components/bidder-list.tsx` | New: the searchable, filterable bidder list. |
| `frontend/src/app/[lang]/officer/tenders/[id]/bidders.tsx` | Uses it; works out each bidder's status as before. |
| `frontend/src/i18n/dictionaries/en.json`, `mr.json` | New `bidderFilters` texts. |

Not tested (type-check and lint only).

## 2026-12-08: Shortfall card redesigned (one compact card)

The shortfall box on a bid's Results page is now one card: on the left, the title, the email
status, the email and reply-by date, and two short hints; on the right, Document ▾, Upload file
and Mark verified on one line. Amber border and a light yellow fill while open (to stand out), with
more space between it and the Results card. Uploaded files are listed below as before.

| File | Change |
|---|---|
| `frontend/src/components/shortfall/shortfall-panel.tsx` | New card layout. |
| `frontend/src/components/document-uploader.tsx` | New `compact` option: one inline row, no hint line; progress shows only while uploading. Other uploaders unchanged. |
| `frontend/src/i18n/dictionaries/en.json`, `mr.json` | `shortfall.hintChoose`, `shortfall.hintNoAi`. |

Not tested (type-check and lint only).

## 2026-12-08: Region and date filters (Technical and Price Evaluation)

Not tested (as asked). Migration applied; existing tenders given a region by the script below.

**Region**: tenders now have a PWD region (Mumbai, Konkan, Pune, Nashik, Chhatrapati
Sambhajinagar, Amravati, Nagpur). The list and each region's districts (English, old names,
Marathi) are in `domain/regions.yaml`. A tender gets its region:
- New tender / Upload tender: a Region dropdown. In Upload tender, left empty, it is guessed from
  the district names printed in the papers (whole words, no AI); a generated tender is guessed
  from its notice values.
- Any time from the tender page: the region pill beside the reference (officers), saved at
  once, audit `tender.region_changed`.
- Existing tenders: `python scripts/guess_tender_regions.py` (run once; title, details and first
  pages of the tender's papers). Result: 5627/2026-27, MahaTenders-1353319, PWDE-2026-001 Nashik;
  RAESD/OW/5118 Konkan; OW/MH/RB/7046/2026-27 Mumbai.

**Filters**: one compact bar (same on both lists): search (Technical Evaluation: in the browser;
Price Evaluation: kept in the address as `?q=`, looks in reference, name of work and qualified
bidders' names) · **Region ▾**
(all / one / not set) · **Created ▾** (the date the tender was created, for now the only date filtered on; All time,
This month, Last 3 months, This financial year (1 April to 31 March), or a custom From/To range) ·
**Filter (n)** on the right: how many filters are on, what they are, and Clear all filters. Below
the bar: the status and source chips in one row and "Showing n of N tenders" on the right. The choice is kept in the page address
(`?region=nashik&from=...&to=...`), so refresh, back and shared links keep it.
Technical Evaluation filters in the browser (status, source and search work on top, their
counts follow the filter); Price Evaluation filters on the server. Both lists show each tender's
region (Price Evaluation shows it where the sample's empty district was).

Database: one new optional column `tenders.region` (indexed); nothing else changed.

| File | Change |
|---|---|
| `domain/regions.yaml` | The 7 regions and their districts. |
| `backend/app/services/regions.py` | Loads the list; `guess_region(text)` (most-mentioned region, ties to the first). |
| `backend/app/models/tender.py`, `migrations/versions/20261208_2b7e9d4f1a63_tender_region.py` | `region` column. |
| `backend/app/schemas/tender.py` | `region` on create and read; `TenderRegion`. |
| `backend/app/api/routes/tenders.py` | Region checked on create; Upload tender takes `region` or guesses it; `PUT /tenders/{id}/region`. |
| `backend/app/services/draft_tender.py` | Generated tenders get a guessed region. |
| `backend/scripts/guess_tender_regions.py` | One-time region guess for existing tenders. |
| `frontend/src/lib/regions.ts`, `lib/tender-filters.ts` | Region codes; filter parsing, matching, quick ranges, address. |
| `frontend/src/components/tender-filters.tsx` | The filter bar. |
| `frontend/src/components/region-picker.tsx`, `tender-header.tsx`, `lib/tender-actions.ts` | Region pill on the tender page (change it there). |
| `frontend/src/components/tender-list.tsx`, `app/[lang]/officer/tenders/page.tsx` | Technical Evaluation list: filters, region on each row. |
| `frontend/src/app/[lang]/officer/evaluations/page.tsx`, `[ref]/page.tsx`, `lib/price-evaluation.ts` | Price Evaluation list: filters; region shown. |
| `frontend/src/components/new-tender-form.tsx`, `upload-tender-form.tsx`, `app/api/tenders/upload/route.ts`, `lib/tenders-api.ts` | Region in the forms and tender data. |
| `frontend/src/i18n/dictionaries/en.json`, `mr.json` | Region names and filter labels. |

---

## 2026-12-04: Price Evaluation shows the real tenders and qualified bidders (sample data removed)

Not tested (as asked). Screens unchanged; only where their data comes from.

Price Evaluation is a **filtered, live view of Technical Evaluation**, nothing copied or stored:
every page load reads the same backend data (`GET /tenders`, `/tenders/{id}/bids`,
`/tenders/{id}/evaluation`). Tenders: all of them, as in Technical Evaluation. Bidders: only bids
finalised as **Qualified**. Checks on the bidder page: that bid's current results. Prices:
`bids.quoted_amount`; nothing records it yet, so qualified bidders show as "prices sealed".
Stage: "Technical result" while any bid is open, "Prices opened" once all are final.

Safe against deletes: a deleted tender or bid (or one no longer qualified) is gone on the next
load; an old link shows "not found". Links use database ids (tender id, bid id), never the
reference (it may contain "/"). One tender that fails to load is skipped, the rest show. The
AI assessment, city and award note have no data yet and stay hidden; the bidder's Bid ID is shown
where the sample showed the city.

| File | Change |
|---|---|
| `frontend/src/dummy-data/results.ts` | **Deleted** (the three sample tenders); `dummy-data/index.ts` no longer exports it. |
| `frontend/src/lib/price-evaluation.ts` | New: the live loader (`getResultTenders`, `getResultTender`), `rankBidders`, `reportsOverview`, and the result types moved from the sample file. |
| `frontend/src/lib/data.ts` | Re-exports the live functions instead of the sample; `getReportsOverview` is now async. |
| `frontend/src/lib/tenders-api.ts` | Bids carry `quotedAmount`. |
| `frontend/src/app/[lang]/officer/evaluations/page.tsx`, `[ref]/page.tsx`, `[ref]/[bidder]/page.tsx` | Read live data; links by id; "not found" for anything deleted. |
| `frontend/src/app/[lang]/officer/reports/page.tsx` | Figures and tender cards from the same live results. |
| `frontend/src/components/results/bits.tsx` | Types from `lib/price-evaluation.ts`. |

---

## 2026-12-04: Modules renamed: Tenders -> Technical Evaluation, Evaluations -> Price Evaluation

Labels only (English and Marathi); page addresses (`/officer/tenders`, `/officer/evaluations`)
and the code are unchanged. The public home page's "Tenders" link is unchanged.

| File | Change |
|---|---|
| `frontend/src/i18n/dictionaries/en.json`, `mr.json` | `nav.tenders` and `tenders.title`: Technical Evaluation / तांत्रिक मूल्यांकन. `nav.evaluations` and `results.title`: Price Evaluation / दर मूल्यांकन. Two texts that said "the Tenders page" now say Technical Evaluation. |

---

## 2026-12-04: Shortfall (ask the bidder for missing documents by email)

Structure only: **no AI** in this feature yet. Not tested (as asked); migration applied.

Flow:
1. Results page: **Add to shortfall** (officer, open bid, no shortfall yet).
2. Popup: the requirements that are not met or unclear come ticked; other documents can be added
   by name; the officer types the bidder's email and an optional reply-by date; a preview shows
   the email; **Send**.
3. The bid's status becomes `shortfall` (orange badge). The worker sends a fixed English email
   (job `shortfall.email`); its state (queued / sent / failed + reason) is shown, with **Resend**
   after a failure.
4. On the shortfall bid, a small box: the email's state, **one uploader** whose list names only
   the documents asked for plus **Other (additional document)**, the files uploaded so far (each
   with what it is for, and Delete), and **Verify**. The file's type is worked out by the backend
   (the requirement's first evidence type, else `technical_other`). Files are stored and checked,
   not read by the AI. Verify closes the shortfall: a named document with a file counts as
   received, one without as not received; the bid goes back to `under_evaluation` (marked to be
   verified again).

One shortfall per bid (`bid_shortfalls.bid_id` is unique, deleted with the bid). While a bid is
in shortfall it cannot be finalized, and "Verify again" keeps the shortfall status.

Email: Python's `smtplib`. Locally `SMTP_HOST` defaults to **Mailpit** (docker-compose): every
email is caught at http://localhost:8025 and none leaves. Setting `SMTP_HOST`/`SMTP_PORT`/
`SMTP_TLS`/`SMTP_USER`/`SMTP_PASSWORD`/`MAIL_FROM` in `.env` sends real email to the address the
officer typed, with no code change.

| File | Change |
|---|---|
| `backend/app/models/enums.py` | `BidStatus.SHORTFALL`; new `EmailStatus` (queued, sent, failed). |
| `backend/app/models/shortfall.py`, `models/__init__.py` | New `BidShortfall`: bid_id (unique), missing list, email, reply_by, email_status, email_error, sent_at, created_by, resolved_at, resolved_by. |
| `backend/migrations/versions/20261204_6d1f8b3a4c27_bid_shortfalls.py` | Allows status `shortfall` on bids; creates `bid_shortfalls`. |
| `backend/app/api/routes/shortfall.py`, `main.py` | GET shortfall; POST preview, send, resend, documents (upload without AI; `item` links it to a named document, none = additional), verify (received = has a file). Audit: `bid.shortfall_sent`, `bid.shortfall_resent`, `bid.shortfall_verified`. |
| `backend/app/schemas/shortfall.py` | Request and response shapes. |
| `backend/app/services/shortfall_email.py` | The fixed English template (text and HTML) and the SMTP sending. |
| `backend/app/services/shortfalls.py` | Shared helpers (letter details, the bid's shortfall, files uploaded since it was sent). |
| `backend/app/jobs/send_shortfall_email.py`, `jobs/runner.py` | The email job; a crashed job marks the email failed. |
| `backend/app/services/document_upload.py`, `jobs/inspect_document.py` | `read_with_ai=False` / `no_ai` payload: the file is checked but not sent to the AI. |
| `backend/app/api/routes/evaluation.py`, `tenders.py`, `jobs/check_bid.py`, `jobs/find_parts.py` | `shortfall` counts as an open bid; finalize refused while in shortfall; verify keeps the status. |
| `backend/app/core/config.py`, `.env.example`, `docker-compose.yml` | SMTP settings; Mailpit service (ports 8025 web, 1025 SMTP), used unless `.env` names a mail server. |
| `frontend/src/components/shortfall/shortfall-dialog.tsx` | The popup. |
| `frontend/src/components/shortfall/shortfall-panel.tsx` | Shortfall box on the bid page: email state, resend, upload remaining, verify. |
| `frontend/src/lib/shortfall-api.ts`, `lib/shortfall-actions.ts` | Fetch and server actions. |
| `frontend/src/app/[lang]/officer/tenders/[id]/bids/[bidId]/page.tsx`, `results-step.tsx` | Show the panel and the button. |
| `frontend/src/components/document-uploader.tsx`, `app/api/uploads/route.ts` | `shortfall` uploads go to the shortfall endpoint. |
| `frontend/src/lib/evaluation-api.ts`, `components/status-badge.tsx`, `tenders/[id]/bidders.tsx` | `shortfall` status, badge and list state. |
| `frontend/src/i18n/dictionaries/en.json`, `mr.json` | Labels (English and Marathi; the email itself is English). |

---

## 2026-12-04: AI cost plan, feature F (rule criteria in code, focused matching)

> **Reverted on 2026-12-10** (see "Back to the old AI workflow" above). Kept here as a record.

Plan: `docs/ai-cost-optimisation-and-architecture.pdf`, feature F. Not tested (as asked).
Behind the setting `AI_FOCUSED_MATCHING` (on); set it to `false` to go back to the old way.

What it does, in the bidder check (`bid.check`):
- Criteria that a code rule decides (licence, PWD registration, turnover, works, bid capacity,
  GST, PAN, fee, EMD...) are **no longer sent to the AI**; the rules decide them from the fields
  already read. Only criteria without a rule (and the 6 information items) go to the AI.
- Each of those is shown **only the pages of the document types it needs** (the criterion's
  `evidence_doc_types`), plus pages whose type is not known. No types: every page, as before.
- 10 requirements per request (was 6). The first request runs alone so the provider caches the
  shared start; the rest then run together.
- Safety: an answer "not found" from only some pages proves nothing, so those requirements are
  asked once more with every page before the answer counts. The quoted proof must be on a page
  the AI was shown.

| File | Change |
|---|---|
| `backend/app/jobs/check_bid.py` | Works out each page's document type (saved parts, else parts the AI found, else the file's type, else the page's label); leaves rule criteria to code; gives each requirement its pages. The job result also says how many criteria were left to the rules. |
| `backend/app/ai/match.py` | `PER_CALL` 10. Pages carry a document type; requirements carry their pages. Requests grouped by the pages they need; first request alone; "not found" from a subset asked again with every page; proof checked only against pages shown. The AI's instructions say it may see only some pages. |
| `backend/app/services/bid_check.py` | `INFORMATION_TYPES`: the 6 information items look in "other" pages (none has a type of its own) plus pages of unknown type. |
| `backend/app/ai/find_parts.py` | Page notes also keep each page's document type (from now on; older notes use the file's parts). |
| `backend/app/core/config.py`, `.env.example` | New setting `AI_FOCUSED_MATCHING` (default true). |

### Notes

- Lost on purpose: the AI's second opinion on rule criteria (before, a rule pass could become
  Needs review if the AI disagreed). Code alone decides those now.
- The plan asks to compare old and new on 5 bidders the officer already checked: no answer
  should flip between met and not met, and doubtful / not found answers should not increase.
- No database change.

---

## 2026-12-04: AI cost plan, task 1 (features A and B)

> **Reverted on 2026-12-10** (see "Back to the old AI workflow" above). Kept here as a record;
> the `llm_usage` table it added was dropped by migration `5f3a1c8e2d47`.

Plan: `docs/ai-cost-optimisation-and-architecture.pdf`, step 1. Builds on the usage recording
added on 2026-12-03 (ticket 0: `app/ai/usage.py`, `app/ai/prices.py`). Not tested (as asked).

What it does: each AI call can now choose its reasoning level (`effort`), the cheaper flex price
tier (`cheap=True`) and image sharpness (`detail`); defaults keep today's behaviour. Every AI call
made by a background job is stored as one row in the new `llm_usage` table, with reasoning
tokens and the price tier. Reading the tender into a checklist now uses the flex tier.

### Database (PostgreSQL, database `mahatender`)

| Table | Change |
|---|---|
| `llm_usage` | **New.** One row per AI call: job, job kind, step, model, tier, effort, outcome, error type, input / cached / output / reasoning tokens, attempts, fallback, seconds, estimated cost, price-table version, tender, bid, document. No prompts or bidder text. Applied locally (migration `3e7a9c51b2d6`). |

### Backend

| File | Change |
|---|---|
| `backend/app/ai/llm.py` | `complete_json` (protocol, OpenAI client, FakeLLM) takes `effort`, `cheap`, `detail`. The caller's effort wins over the global one. `cheap=True` uses `service_tier="flex"` with the flex timeout, only inside background jobs; if OpenAI refuses flex (429 "resource unavailable", or 400 naming the tier) the call is sent once more at the normal tier, and both attempts are recorded. Reads reasoning tokens and the tier used. `LLMResult` has `reasoning_tokens`. |
| `backend/app/ai/usage.py` | Records reasoning tokens, tier and effort; totals include reasoning tokens; new `in_job()`. |
| `backend/app/ai/prices.py` | New version `openai-list-2026-12-04-flex`: prices per tier (flex taken as half). A call is priced by the tier it used. **Check the numbers against OpenAI's price page.** |
| `backend/app/core/config.py`, `.env.example` | New settings: `AI_MODEL_TRIAGE`, `AI_SERVICE_TIER` (`flex`; empty = normal tier everywhere), `AI_FLEX_TIMEOUT_SECONDS` (900), `AI_OCR` (off), `AI_OCR_MIN_CONFIDENCE` (0.7). OCR settings are used from feature C. |
| `backend/app/models/system.py`, `models/__init__.py` | New model `LlmUsage`. |
| `backend/migrations/versions/20261204_3e7a9c51b2d6_llm_usage.py` | **New.** Creates `llm_usage`. |
| `backend/app/jobs/runner.py` | When a job ends (succeeded or failed), one `llm_usage` row per AI call it made. |
| `backend/app/ai/tender_requirements.py` | Feature B: reading the tender and grouping its requirements pass `cheap=True` (flex). |
| `backend/app/worker/celery_app.py` | Note only: any future task time limit must stay above 900 s. |

### Notes

- AI calls made during a web request (not a job) are logged but not stored in `llm_usage`, and never use flex.
- Every machine that pulls this needs the migration.
- Flex support for gpt-5-mini is not confirmed; if refused, calls fall back to the normal tier.

---

## 2026-12-03: Upload tender without typing any details

Changes the entry below: the officer now **only adds the files and clicks Upload tender**. No
details form. The backend reads the details from the files and creates the tender at once, then
the tender opens.

- No reference printed: the tender gets `UPLOAD-<date-time>`. No name of work printed: the
  file's name. These can be told apart and corrected later.
- Only the estimated cost has no stand-in. If the files don't print it, the page says so and
  shows one box to type it (or add the notice / DTP that gives it).
- If a tender with the same reference already exists, nothing is created; the page says so
  with a link to that tender.
- Where each value came from (value, the words it was read from, AI model) is kept with the
  tender in `tenders.details["read_from_files"]`, and in the audit log (`tender.files_read`).

| File | Change |
|---|---|
| `backend/app/api/routes/tenders.py` | `POST /api/v1/tenders/read-files` **removed**. `POST /api/v1/tenders/upload` now takes only the files (plus `estimated_cost` when the files don't print it): reads the details (new helper `_read_papers`), fills stand-ins as above, answers 422 `{code: "no_cost"}` or 409 `{code: "duplicate", tender_id}`, then creates the tender and stores the files. |
| `frontend/src/app/api/tenders/upload/route.ts` | One step: sends the files (and the cost, if typed). |
| `frontend/src/components/upload-tender-form.tsx` | Rewritten: three file rows and one **Upload tender** button; the cost box appears only when asked for; a link when the tender already exists. |
| `frontend/src/i18n/dictionaries/en.json`, `mr.json` | The `uploadTender` texts replaced to match (English and Marathi). |

Not tested (as asked). The API was restarted.

---

## 2026-12-03: Upload tender (DTP, notice, BOQ)

What it does: a new **Upload tender** button in the Tenders section. The officer adds the
tender's papers (any of DTP, notice, BOQ), clicks **Read details from the files**, checks and
corrects the details that were filled in, and clicks **Create tender**. The tender appears in
Tenders labelled **Uploaded**, with the files as its documents (read like any uploaded tender
file, so the checklist works as before).

How the details are read: one AI call on the first pages of the notice (4 pages; if there is no
notice, the DTP's first 8 pages) plus the BOQ's text (Excel read by Python, or a PDF BOQ's first
3 pages). Code checks the answer: an amount must be printed in the text, a date must be a real
date, the period must be 1 to 120 months. Each filled value shows the words it was read from.
Nothing is saved by "Read details". If AI is off or the files can't be read, the officer types
the details.

### Database

No change.

### Backend

| File | Change |
|---|---|
| `backend/app/ai/tender_facts.py` | **New.** `read_tender_facts`: reads reference (estimate number), name of work, estimated cost, EMD, bid closing, completion months from the papers, with the words each came from, and checks them as above. |
| `backend/app/api/routes/tenders.py` | **New** `POST /api/v1/tenders/read-files` (files `dtp`, `notice`, `boq`; returns the details and quotes; saves nothing; audit entry `tender.files_read` with AI usage). **New** `POST /api/v1/tenders/upload` (the checked details + files: checks every file first, so a bad file leaves no half-made tender; creates the tender; stores each file as a tender document of type `dtp`, `nit` or `boq`). The tender-creating code is shared with `POST /tenders` (new helper `_new_tender`). File rules: DTP and notice must be PDF; BOQ PDF or Excel; at least one file. |

### Frontend

| File | Change |
|---|---|
| `frontend/src/app/api/tenders/upload/route.ts` | **New.** Passes the files (and, to create, the details) to the backend with the login token: `?step=read` or `?step=create`. |
| `frontend/src/components/upload-tender-form.tsx` | **New.** The Upload tender form: three file rows (DTP, Notice, BOQ), "Read details from the files", the details form with "Read from: ..." under each filled value, "Create tender" (opens the new tender). |
| `frontend/src/app/[lang]/officer/tenders/upload/page.tsx` | **New.** The Upload tender page (officers and admins). |
| `frontend/src/app/[lang]/officer/tenders/page.tsx` | **Upload tender** button next to Create a tender. |
| `frontend/src/i18n/dictionaries/en.json`, `mr.json` | New texts (English and Marathi): `tenders.uploadTender` and the `uploadTender` section. |

### Notes

- Not tested (as asked). No automatic tests added.
- The API was restarted to load the new endpoints.
- The tenders list filters were not changed (the "Came from" / "Status" headings and hiding a
  one-status filter were proposed but not asked for).

---

## 2026-12-03: Generated tenders appear in the Tenders section

Plan: [docs/plans/generated-tenders-in-tenders.md](plans/generated-tenders-in-tenders.md)

What it does: when an officer clicks **Generate** in Create tender, the draft becomes a tender
in the **Tenders** section by itself, with its documents. One draft = one tender; generating
the same draft again updates that tender; approving swaps in the final files. Generated files
are stored once (the tender's documents point to the draft's files), and only the newest
preview of a draft is kept.

### Database (PostgreSQL, database `mahatender`)

| Table | Change |
|---|---|
| `tenders` | New column `source` (`uploaded` / `generated`, default `uploaded`, with a CHECK). New column `draft_id` (the draft that made it; unique; FK to `tender_drafts`, set to NULL if the draft is deleted). |
| `documents` | No new columns. A generated tender gets one row per file (dtp, nit, boq) whose `storage_key` is the draft's file. |
| others | No change. |

Applied on the local database (migration `9b4e2c7a1d58`).

### Backend

| File | Change |
|---|---|
| `backend/migrations/versions/20261203_9b4e2c7a1d58_generated_tenders.py` | **New.** Adds `tenders.source` and `tenders.draft_id` (above). |
| `backend/app/models/enums.py` | New `TenderSource` list: `uploaded`, `generated`. |
| `backend/app/models/__init__.py` | Exports `TenderSource`. |
| `backend/app/models/tender.py` | `Tender` gets `source` and `draft_id`. |
| `backend/app/schemas/tender.py` | `TenderRead` (what the API sends for a tender) also sends `source`, `draft_id` and `details` (with `from_draft`: version, approved, template, notice values). |
| `backend/app/services/draft_tender.py` | **New.** `link_tender`: creates or updates the draft's tender from the draft's values (reference = estimate number, title = name of work, estimated cost, EMD, bid end, completion months) and points its documents to the version's files; starts the same reading job as an upload (`document.inspect`). Previews bring the DTP and notice; the BOQ joins on approval (it can't carry a watermark). No duplicate if another tender already has that reference. `tender_problem`: why a draft is not in Tenders yet (missing value, failed checks, reference already used). `completion_months`: "6 Months" / "180 Days" / "1 Year" / days / months -> months. |
| `backend/app/services/tender_drafts.py` | `make_version` (Generate) calls `link_tender` when the documents passed their checks, and lists the older previews to delete; it now returns `(version, AfterCommit)`. `approve_version` calls `link_tender` with the final files and lists this version's previews to delete; returns `AfterCommit`. New `AfterCommit` (jobs to start, files to delete after the save). Storage keys use `DRAFT_FILES`. |
| `backend/app/services/storage.py` | New `exists(key)`. New `DRAFT_FILES = "tender-drafts/"` and `is_draft_file(key)`: files that belong to a draft. |
| `backend/app/api/routes/tender_drafts.py` | Generate and Approve start the tender's document jobs and delete old preview files after saving. Draft responses add `tender` (id, reference) and `tender_problem`. Opening an older version's preview that was deleted makes it again from its saved values. |
| `backend/app/api/routes/tenders.py` | Deleting a bid document never deletes a `tender-drafts/` file. |
| `backend/scripts/link_generated_drafts.py` | **New, run once.** Adds drafts generated before this change to Tenders. Run on the local database: the South Mumbai draft (`b9d47a78...`, version 1) is now a tender with its DTP and notice (preview). |

### Frontend

| File | Change |
|---|---|
| `frontend/src/lib/tenders-api.ts` | New `TenderSource` type. A tender view has `source` and `draft` (draft id, version, approved). |
| `frontend/src/lib/drafts-api.ts` | A draft has `tender` and `tender_problem`. |
| `frontend/src/components/tender-list.tsx` | Each tender shows a **Generated** or **Uploaded** label. A filter All / Generated / Uploaded appears when both kinds are in the list. |
| `frontend/src/app/[lang]/officer/tenders/page.tsx` | Passes each tender's source and the new labels to the list. |
| `frontend/src/components/tender-header.tsx` | Top of every tender page: a **Generated** label, and for a generated tender "Made with Create tender, version N", **Preview, not approved yet** / **Approved**, and **Open draft**. (Now an async server component, to read the texts.) |
| `frontend/src/app/[lang]/officer/drafts/[id]/page.tsx` | Under Generate: "Added to Tenders as <reference> - Open tender", or why it is not in Tenders yet. |
| `frontend/src/i18n/dictionaries/en.json`, `mr.json` | New texts (English and Marathi): `tenders.source`, `allSources`, `fromDraft`, `openDraft`, `preview`, `approved`; `drafts.inTenders`, `openTender`, `notInTenders`. |

### Notes

- Not tested (as asked). No automatic tests were added yet (plan step 5).
- Generate with documents that failed their checks does not create the tender; the draft page
  says why.
- Generating again replaces the tender's generated documents; a corrigendum or other file the
  officer uploaded to that tender stays. The checklist then asks to be confirmed again
  (the documents changed), as for any change of tender papers.
- The API and worker were restarted to load the new code.
