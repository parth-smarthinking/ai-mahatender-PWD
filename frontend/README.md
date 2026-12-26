# MahaTender AI: frontend

Next.js web app for department officers and bidders, in English and Marathi.

> **Officer-only for now.** The bidder side is switched off: its pages are parked in
> `src/app/[lang]/_bidder/` (a private folder, so no URLs), bidder accounts are refused at
> sign-in, and every other switched-off line is marked `BIDDER SWITCHED OFF`.
> `src/app/[lang]/_bidder/README.md` says how to bring it back.
All pages work today with **dummy data** (`src/dummy-data/`); sign-in comes later with the backend.

## Run it

Needs Node 20+ and pnpm.

```bash
cd frontend
pnpm install
cp .env.example .env.local   # API_BASE_URL of the FastAPI backend
pnpm dev                     # http://localhost:3000
```

Other commands: `pnpm build` (production build, also type-checks), `pnpm lint`.

The top bar checks the local FastAPI server at `/health/ready`. Start the infrastructure,
API and Celery worker using the [root setup guide](../README.md#getting-started).

## Connected to the backend (live)

| Feature | Backend API | Frontend |
|---|---|---|
| System status dot | `GET /health/ready` | `components/backend-status.tsx` |
| Sign in | `POST /api/v1/auth/login` | `/login` page, `lib/auth-actions.ts` (token kept in an httpOnly cookie) |
| Who is signed in, role checks | `GET /api/v1/auth/me` | `lib/auth.ts`, `components/role-gate.tsx`, user menu in the top bar |
| Manage users (admins) | `GET/POST/PATCH /api/v1/users` | `/officer/users`, `lib/users.ts`, `lib/user-actions.ts` |
| Tenders list, create a tender | `GET/POST /api/v1/tenders` | `/officer/tenders`, `/officer/tenders/new`, `lib/tenders-api.ts`, `lib/tender-actions.ts` |
| Tender detail, add bidders | `GET /api/v1/tenders/{id}`, `GET/POST .../bids` | `/officer/tenders/[id]` |
| Upload files (tender or bid) | `POST .../documents`, `POST .../bids/{bid}/documents` | `components/document-uploader.tsx` → route handler `app/api/uploads` |
| Background check of each file | `GET /api/v1/jobs/{id}` | polled by the uploader via `app/api/jobs/[id]` |
| Download a file (audited) | `GET /api/v1/documents/{id}/download` | `app/api/documents/[id]/download` |
| AI reading of each file (step 5) | `extracted` on each document | tender detail, `components/ai-extraction.tsx` |
| Criteria from the template, edit, add, delete (step 6) | `/criteria-templates`, `/tenders/{id}/criteria` | `/officer/tenders/[id]/criteria`, `lib/evaluation-api.ts`, `lib/evaluation-actions.ts` |
| Start / rerun the evaluation, the matrix (step 7) | `POST .../evaluation/start`, `/rerun`, `GET .../evaluation` | `/officer/tenders/[id]/evaluation`, `components/evaluation/live-matrix.tsx` |
| One bid: reasons, evidence, decide, accept all, finalize (step 7) | `GET/PUT/POST .../bids/{bid}/evaluation/...` | `/officer/tenders/[id]/bids/[bidId]`, `components/evaluation/decision-form.tsx` |
| Read criteria from the NIT by AI (feature A) | `POST .../criteria/from-nit`, `GET /jobs/{id}` | Criteria tab, `components/criteria/nit-*.tsx` (summary via `?nit_job=`) |
| Publish a draft tender | `POST /tenders/{id}/publish` | Publish button on the tender overview |
| Create tender with AI: pick the division's template (7 today, searchable), fill its form in steps (Dhule has a Schedule B items table: `components/drafts/items-table.tsx`, `lib/draft-items.ts`), generate DTP + notice + BOQ, approve, download (feature D) | `/tender-drafts/...` | `/officer/drafts/*`, `lib/drafts-api.ts`, `lib/draft-actions.ts`, `components/drafts/`, route handlers `app/api/drafts/transcribe` and `app/api/drafts/[id]/versions/...` (preview inline, download) |
| Bidder: firm, published tenders, pre-check (feature B) | `/bidder/company`, `/bidder/tenders`, `/bidder/prechecks/...` | `/bidder/*`, `lib/bidder-api.ts`, `lib/bidder-actions.ts`, `components/precheck/` |

Access rules: `admin`, `tender_officer`, `evaluator` use `/officer/*`; `bidder` uses `/bidder/*`;
only `admin` sees Manage users; evaluators can view tenders and files but not change them.
In the evaluation, evaluators can decide criteria and accept clear answers; only officers and
admins change criteria, start or rerun the evaluation and finalize a bid. Criteria are locked once
the evaluation starts.
Officers see only their own department's tenders (the backend enforces this).
Demo accounts are listed in `.env.example`.

Still sample data (`src/dummy-data/`, read through `lib/data.ts`): price analysis and reports
(shown as a "sample" for tender PWDE-2026-001 until backend step 8+), the low-quote alerts on the
officer home, the old Draft NIT assistant (`/officer/nit`, no longer in the menu: "Create tender with AI" replaces it), and the bidder's document vault and help desk.
Pre-checks are private to the bidder's firm: officers never see them.

To load the step 0 sample tender (5 bidders, 48 files) into a fresh backend through the API:

```bash
backend/.venv/bin/python tools/load_sample_tender.py
```

## Pages

| Who | Page | URL (`/en` or `/mr` first) |
|---|---|---|
| Everyone | Welcome (officer card only while the bidder side is off) | `/` |
| Public | Front page: what the system is, how a tender moves through it | `/` |
| Public | Officer sign-in | `/login` |
| Officer | Home: totals, coming dates, where every tender stands, what waits, results so far, latest steps | `/officer` |
| Officer | Tender register: filters, pages | `/officer/tenders` (`?q=`, `&status=`, `&source=`, `&region=`, `&created=`, `&page=`) |
| Officer | Upload an existing tender: papers, check what was read, save | `/officer/tenders/upload` |
| Officer | One tender: its bidders, with the checks and the step of each; add a bidder | `/officer/tenders/{id}` |
| Officer | Eligibility checklist: the confirmed version, its history; prepare the next one | `/officer/tenders/{id}/criteria` (`?edit=1`, `&item=`, `?history=1`) |
| Officer | Evaluation matrix: every bidder against every item | `/officer/tenders/{id}/evaluation` |
| Officer | The tender's own documents | `/officer/tenders/{id}?view=documents` |
| Officer | One bidder in four steps: upload, checklist, signatures, results | `/officer/tenders/{id}/bids/{bidId}` (`?step=`) |
| Officer | Ask a bidder for missing documents, and follow it up | `/officer/tenders/{id}/bids/{bidId}/shortfall` |
| Officer | A document beside the values read from it; a page with the proof marked | `.../bids/{bidId}/documents/{docId}`, `/officer/tenders/{id}/view/{docId}` |
| Officer | Price evaluation: list; upload BOQs and rank, or the ranking; one bidder | `/officer/evaluations`, `/{id}`, `/{id}/{bidId}` |
| Officer | Reports: the figures of a financial year, and the reports to sign | `/officer/reports` (`?year=`) |
| Officer | Create tender with AI: template, form in steps, versions, history | `/officer/drafts`, `/{id}/form`, `/{id}`, `/{id}/history` |
| Admin | Users: add, change the role, switch off | `/officer/users` |
| Officer | Help: fixed answers, search | `/officer/help` |
| Bidder | Home (with the firm's name) | `/bidder` |
| Bidder | Register the firm; start a check; earlier checks | `/bidder/check` |
| Bidder | One pre-check: upload files, checklist, what to fix (re-checks by itself while reading) | `/bidder/check/{id}` |
| Bidder | Published tenders, search by words and amount | `/bidder/tenders` |
| Bidder | Tender detail: criteria with limits, documents to upload | `/bidder/tenders/{id}` |
| Bidder | My documents, with expiry and quality alerts | `/bidder/documents` |

## Structure

```
src/
  proxy.ts                  adds the language to URLs that lack one (/ -> /en or /mr)
  dummy-data/               ALL fake data (see its README). Replaced by the backend later.
  app/
    globals.css             design tokens: colours, radius, fonts
    [lang]/                 every page sits under its language
      officer/...           officer pages (see table above)
      _bidder/...           bidder pages (parked, switched off)
      **/loading.tsx        skeleton shown while a page that reads the URL loads
  components/
    ui/                     shadcn/ui components (our own copies, safe to edit)
    paper.tsx, register.tsx   the design's shared parts (look: app/paper.css, pk- and rg-)
    app-shell.tsx, nav-links.tsx   the side panel and the page area
    portal/                 the public pages' strip and emblem
    officer-home/           the officer's home
    tenders/, tender-header.tsx   the register, a tender's head, its bidders, the AI reading
    bid/, verification/, shortfall/   one bidder: head, steps, results, letters
    drafts/                 Create tender with AI
    criteria/               edit / add a requirement (client)
    action-button.tsx       one button that runs a Server Action, with confirm and errors
  features/pricing/, features/reports/   Price evaluation and Reports
  i18n/
    dictionaries/en.json    all English text
    dictionaries/mr.json    all Marathi text (have a native speaker review it)
  lib/
    data.ts                 THE place pages get data from (dummy now, backend later)
    bidder-api.ts, bidder-actions.ts   bidder firm, tenders, pre-check (feature B)
    evaluation-rules.ts     overall result for the sample data
    evaluation-api.ts       criteria + evaluation reads (steps 6-7)
    evaluation-actions.ts   criteria + evaluation Server Actions (every button and form)
    format.ts               ₹ amounts (Indian grouping), lakh/crore, dates, {placeholders}
    api.ts                  calls to the FastAPI backend (server side only)
```

## Rules we follow

- **Look: "Paper & Ink".** The design is in `docs/design/` (one HTML file per screen, and a page map
  in its README); pages follow it exactly and add nothing to it. Off-white cards on paper grey,
  teal for actions, navy for reference numbers; green, amber and red only for results. Colours and
  type are tokens in `app/globals.css`; parts that many screens share are in `app/paper.css` and
  `components/paper.tsx`. Type: Noto Sans (+ Devanagari) and Noto Sans Mono for numbers.
  Sizes are in rem: A− and A+ in the side panel change the size of everything.
- **3D only where it means something.** `components/drafts/document-stack.tsx`: the DTP, notice
  and BOQ as sheets that assemble as steps are filled, then get stamped and sealed. Pure CSS 3D,
  no WebGL; all motion is 150–260 ms and off for `prefers-reduced-motion`.

- **Plain words, big targets.** 16px text, 40–48px buttons, one main action per card.
- **Never colour alone.** Every status has a colour, an icon and a word.
- **Every text in both languages.** Add a key to `en.json` and `mr.json` together.
- **Pages never import dummy data.** They call `lib/data.ts`; connecting the backend changes one file.
- **Server components by default.** `"use client"` only for interaction (grid, drawer, search, chat, forms).
- **The system suggests, officers decide.** Every answer shows its reason and evidence; overriding
  one needs a reason of 10+ characters (the backend refuses shorter ones; it goes into the audit log).
- **Ranks count only qualified bidders.** A bid pending clarification gets no L1/L2 rank.

## Build plan

| Step | Scope | Status |
|---|---|---|
| F1 | Foundation: design system, languages, app shell | Done |
| F2 | Sign-in and roles (with backend step 3) | Done |
| F3–F8 | All officer and bidder pages on dummy data | Done |
| F9 | Connect each `lib/data.ts` function to the backend as its API is ready | Steps 1–7 done; prices, reports, bidder side next |
| F10 | Accessibility pass, performance, production build | |
