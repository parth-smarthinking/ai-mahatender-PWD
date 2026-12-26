# New UI: design files and page map

The design is the claude.ai artifact **MahaTender AI — UI redesign** (https://claude.ai/artifact/BCvsqP5fS3oCNTrsLNZMTL). `paper-and-ink/` holds a copy of its version of 26 December 2026: one `.dc.html` file per screen, and `DesignSystem.dc.html` with the colours, type and basic parts. The **Design** column below names the file. The four `Bidder*` files are for later: the bidder side is switched off.

The HTML is the picture to build from. It is not pasted into the app: sign-in, live data, English and Marathi, and role limits stay in the existing pages.

## Rules for the new UI

- Every page works in English and Marathi. All text comes from `frontend/src/i18n/dictionaries/`. Marathi is often longer than English.
- Every status has a word and an icon, never colour alone.
- Evaluators see the same pages without the buttons marked *officer*. Only admins see Users.
- No CDN links. Fonts and scripts are served by the app itself.
- **Exactly the design, nothing extra.** No part, button or line is added that the design does not show. A part that the system has no data for keeps its place and says so, with a dash or a short sentence.
- A page loads each thing once, and work in progress is followed with one small request, not by reloading the page.
- A button or number that the backend does not have is listed under "New in the design" before it is built.

## Screens

`{t}` is a tender, `{b}` a bidder. Addresses start with `/en` or `/mr`. Files are under `frontend/src/app/[lang]/`.

### 1. Frame and entry

| # | Screen | Address | File | Must have | Design |
|---|---|---|---|---|---|
| 1 | Frame: sidebar, top bar, language switch, user menu, system status; phone menu | every officer page | `officer/layout.tsx`, `components/app-shell.tsx` | Home, Tenders, Price evaluation, Reports, Create tender, Help; Users for admins | `Sidebar` (no top bar) |
| 2 | Welcome | `/` | `page.tsx` | Link to sign in | `Main` |
| 3 | Sign in | `/login` | `login/page.tsx` | Remember me; wrong password; too many tries | `Login` |
| 4 | Officer home | `/officer` | `officer/page.tsx` | Four totals, tenders in evaluation, what needs attention | `Dashboard` |

### 2. Tenders

| # | Screen | Address | File | Must have | Design |
|---|---|---|---|---|---|
| 5 | Tender list | `/officer/tenders` | `officer/tenders/page.tsx` | Search, region and date filters; create and upload *officer* | `Tenders` |
| 7 | Upload tender | `/officer/tenders/upload` | `officer/tenders/upload/page.tsx` | *officer* only; choose files, check what was read, save; tender exists already | `UploadTender` |
| 8 | Tender: bidders | `/officer/tenders/{t}` | `officer/tenders/[id]/bidders.tsx` | Each bidder's state; add a bidder *officer*; make the report *officer* | `TenderHeader`, `TenderDetail` |
| 9 | Tender: papers and facts | `/officer/tenders/{t}?view=documents` | `officer/tenders/[id]/page.tsx` | Files with what the AI read; upload, publish *officer*; reading in progress | **missing** (only a tab in `TenderHeader`) |
| 10 | Criteria | `/officer/tenders/{t}/criteria` | `officer/tenders/[id]/criteria/page.tsx` | Template, edit, add, delete *officer*; AI reading; locked | `Criteria` (confirmed state only) |
| 11 | Evaluation matrix | `/officer/tenders/{t}/evaluation` | `officer/tenders/[id]/evaluation/page.tsx` | Tenders evaluated the old way, all bids at once | `Evaluation` |

### 3. One bidder

| # | Screen | Address | File | Must have | Design |
|---|---|---|---|---|---|
| 12 | Step 1: files | `/officer/tenders/{t}/bids/{b}?step=upload` | `.../bids/[bidId]/upload-step.tsx` | Drop files; progress of each; type of each; split a merged PDF; delete | `BidHeader`; **the page itself stays as it is** (not `BidUpload`) |
| 13 | Step 2: checklist | `?step=checklist` | `.../checklist-step.tsx` | Values to fill in; AI suggestions; confirm; papers changed | `BidChecklist` |
| 14 | Step 3: signatures | `?step=signatures` | `.../signatures-step.tsx` | Pictures; approve, reject, not a signature; search running | `BidSignatures` |
| 15 | Step 4: results | `?step=results` | `.../results-step.tsx` | Four main checks; items to decide first; the document open beside them at the right page; decide with a reason; finalise; verify again | `BidResults` |
| 16 | Shortfall panel | on 12 to 15 | `components/shortfall/shortfall-panel.tsx` | What was asked for, email state, upload what came, close | `Shortfall` (a page of its own) |
| 17 | One document | `.../bids/{b}/documents/{d}` | `.../documents/[docId]/page.tsx` | Page beside the values the AI read | `DocViewer` |
| 18 | One page, words marked | `/officer/tenders/{t}/view/{d}?page=` | `officer/tenders/[id]/view/[docId]/page.tsx` | The proof in yellow | `DocViewer` |
| 19 | Bidder, old way | `/officer/tenders/{t}/bids/{b}` | `.../legacy-bid.tsx` | Only for tenders of screen 11 | **missing** |

### 4. Price evaluation and reports

| # | Screen | Address | File | Must have | Design |
|---|---|---|---|---|---|
| 20 | Price list | `/officer/evaluations` | `officer/evaluations/page.tsx` | One card per tender; prices sealed; L1 | `PriceEvaluation` |
| 21 | One tender's prices | `/officer/evaluations/{t}` | `officer/evaluations/[ref]/page.tsx` | Upload priced BOQs, rank *officer*; ties; ranking out of date | `PriceUpload`, `PriceRanked` |
| 22 | One bidder's price | `/officer/evaluations/{t}/{b}` | `officer/evaluations/[ref]/[bidder]/page.tsx` | Position and document check | `PriceBidder` |
| 23 | Reports | `/officer/reports` | `officer/reports/page.tsx` | Totals, three charts, link to each tender | `Reports` |

### 5. Create tender, users, help

| # | Screen | Address | File | Must have | Design |
|---|---|---|---|---|---|
| 24 | Create tender | `/officer/drafts` | `officer/drafts/page.tsx` | Choose a template; earlier drafts | `Drafts` |
| 25 | Form in steps, and review | `/officer/drafts/{d}/form` | `officer/drafts/[id]/form/page.tsx` | Steps from the template; missing values; items table; generate | `DraftForm` |
| 26 | One draft | `/officer/drafts/{d}` | `officer/drafts/[id]/page.tsx` | Versions, preview, checks, approve, download | `DraftVersion` |
| 27 | Draft history | `/officer/drafts/{d}/history` | `officer/drafts/[id]/history/page.tsx` | Who changed what, when | `DraftHistory` |
| 28 | Users | `/officer/users` | `officer/users/page.tsx` | Admins only: add, change role, switch off | `Users` |
| 29 | Help | `/officer/help` | `components/help-page.tsx` | Sample answers only: no backend yet | `Help` |
| 30 | Not found, and failed | any | `officer/not-found.tsx`, `officer/error.tsx` | Way back; try again | **missing** |

### Pop-ups

| # | Pop-up | File | Design |
|---|---|---|---|
| P1 | Are you sure? | `components/confirm-dialog.tsx` | **missing** |
| P2 | Ask for missing documents (email or letter) | `components/shortfall/shortfall-dialog.tsx` | `Shortfall` (page, not a pop-up) |
| P3 | Make the technical report | `features/reports/components/generate-report-dialog.tsx` | **missing** |
| P4 | After ranking: comparative statement, open the prices again | `features/pricing/components/ranked-actions.tsx` | `PriceDialogs` |

### Needed on every screen

Loading (each page has a `loading.tsx`), empty list, failed action, and a phone width.

### No design needed

- `/officer/nit`: sends people to Create tender.
- `/officer/tenders/{t}/price` and `/officer/reports/{id}/{type}`: old sample-data pages. Real tenders use screens 21 and P3.
- `_bidder/`: the bidder side is switched off.

## Words for a status

| Of | Values |
|---|---|
| Tender | draft, published, bid closed, under evaluation, evaluated, awarded, cancelled |
| Bid | submitted, under evaluation, clarification requested, shortfall, qualified, disqualified, withdrawn; and "verify again" |
| Requirement | met, not met, unclear, not applicable |
| File | uploaded, being checked, being read, read, failed |

## New in the design

Things that the app or the backend does not have yet. Decide on each before it is built. Until then that part is left out: an invented number or date never appears.

| Screen | What | Backend needed? | Decision |
|---|---|---|---|
| Home | Important dates, and the moving list of them | Built from what is stored: bid closing, shortfall replies, and for a tender made with "Create tender" its pre-bid meeting and the openings. Not stored: committee meetings, clarification, security and agreement dates (these need a table of dates) | **Built** (26 Dec 2026) without the last four |
| Home | Pipeline columns "Awarded" and "Report signed" | Yes: nothing sets either today | Shown as in the design, with "–, Not recorded yet" |
| Home | Recent activity | Small: read the audit log | **Built** (`/dashboard/activity`) |
| Home | "Waiting 2 days", priced BOQs still to upload, letters to sign | Small: more kinds in `/dashboard/attention` | **Built.** A letter given by hand is recorded only after it was given, so "ready to sign" can't be known; the row is for a letter whose email failed |
| Tenders, Price evaluation | Pages, sorting, filter by source | Small: filters on `/dashboard/tenders` | **Built** |
| Tender | Overview tab | Small, or join it with Tender documents | As drawn: Overview and Bidders show the same list |
| Criteria | Version history of the checklist | Small: the versions are stored | **Built** (`/tenders/{id}/criteria/versions`) |
| Bidder, checklist | A tick to leave an item out for one bidder | No such rule today: a checklist is for every bidder | |
| Document | Correct a UDIN by hand | Small: it is not one of the values an officer can correct | |
| Prices, ranked | Item-wise comparison of rates | Small: the rates are stored, the API gives totals only | |
| Prices, ranked and one bidder | AI assessment ("Strong"), similar work, price check | Yes: a new AI feature, with its own quality test | |
| Prices, ranked | Recommend and record the officer's decision (award) | Yes | |
| Prices | A bidder's city | Yes: not stored | |
| Reports | Figures by financial year, documents read, reasons, all in one request | Yes: one new endpoint | |
| Users, side panel | Designation (Executive Engineer), choice of department | Yes: a new column; a list of departments | |
| Portal home | Notices, open tenders, contact, help desk phone and email | Text to supply; open tenders need a public endpoint | Texts as drawn. "[Help desk phone]" and "[Help desk email]" wait for the real ones. "Open tenders" and "For bidders" lead to the sign-in page, which says that the bidder side is not open |
| Portal home, sign in | Privacy policy, terms, accessibility statement; the wording of the legal notice | Text from the department | Shown as drawn; they open nothing until the texts exist |

## Decided

- **The UI is the design exactly, with nothing added to it; the old layouts are removed.** A state or a pop-up that the design does not draw (empty, failed, editing the checklist, a tender's documents, "are you sure?") is built from the design's own parts, as plainly as possible. (26 December 2026)
- **"New tender" by hand (screen 6) is gone.** The design makes a tender from its papers (Upload tender) or with AI.
- **A tender's word** ("Draft", "Under evaluation", "Evaluated") is worked out from its bids, because bidders are verified one by one while the stored status is still "draft" (`dashboard/queries.py` `state_of`).
- **"Price evaluation" at the top of a tender is removed, and every tender in the Price Evaluation list opens its price page,** also before the technical result is final (it then says what comes first). Asked for by the user. (26 December 2026)
- **Publish** has no place in the design. It stays on the tender's documents, in the head of the list.
- **Screen 12, a bidder's files (step 1), keeps its current layout and behaviour.** `BidUpload` is not used. It takes only the shared colours, type, frame and bidder header, so that it matches the pages around it. (26 December 2026)

## Before the first page

- **Permission.** The design shows "Government of Maharashtra" and says that it is a Government computer system. The department has to agree to that wording and to the use of its name.
- **"Files stay on the department's own server."** With Claude or OpenAI switched on, pages of the files are sent to that company. The sentence must be true for the system as it is installed.
- **Fonts.** The design loads Noto Sans from Google. The app serves it itself (`next/font`).
- **Phone width.** All screens are drawn 1440 px wide, without rules for a small screen.

## Order of work

Done on 26 December 2026: every officer, evaluator and admin page, the portal and the sign-in page.

Not done: the bidder side. It is switched off (`app/[lang]/_bidder`), and its designs are kept here for when it opens.

After a change to a page, check it in English and Marathi, desktop and phone, admin, officer and evaluator, then `pnpm lint` and `pnpm build`.
