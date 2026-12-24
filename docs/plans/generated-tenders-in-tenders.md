# Plan: generated tenders appear in the Tenders section

Status: **built on 2026-12-03** (steps 1-4 and the existing-data script; step 5, automatic
tests, not written yet). What changed where: [docs/CHANGES.md](../CHANGES.md).

## Goal

When an officer clicks **Generate** in Tender drafting, the system creates a tender in the
**Tenders** section automatically, with its generated documents (DTP, notice, BOQ). The officer
does nothing extra.

- One draft = one tender. Every new draft gives a new tender.
- Generating the **same** draft again updates **that** tender (no duplicate copies).
- This app is for officers only. There is no bidder role in this flow.
- Uploaded tenders keep working exactly as today.
- A separate, later part: an **Upload tender** button in Tenders (see the end of this file).

## What the officer sees

1. Fills a draft in Tender drafting and clicks **Generate**.
2. The draft page shows: **"Added to Tenders: Open tender"**.
3. In **Tenders** the new tender is listed with the label **Generated**.
4. Opening it shows its details filled in and its DTP, notice and BOQ in the documents list,
   ready for bidders' documents and verification.

```
Tenders
| Reference     | Name of work                  | Came from  | Status    |
| OW/MH/7046    | South Mumbai electrical work  | Generated  | Draft     |
| RAESD/OW/5118 | Electrical installation...    | Uploaded   | Published |
Filter: [All] [Generated] [Uploaded]
```

## Step 1: database (one migration)

Database: PostgreSQL, database `mahatender` (the `postgres` container).

| Table                    | Change                                                         |
|--------------------------|----------------------------------------------------------------|
| `tenders`                | **2 new columns** (below). The only schema change.             |
| `documents`              | No new columns. New rows: one per generated file (dtp, nit, boq), whose `storage_key` points to the draft's existing file. |
| `tender_drafts`          | No change. A draft finds its tender through `tenders.draft_id`. |
| `tender_draft_versions`  | No change. Keeps the values of every version (used to remake old previews). |
| `jobs`, `audit_log`      | No change. New rows only.                                       |

New columns in `tenders`:

- `draft_id` uuid, nullable, FK to `tender_drafts.id`, **unique**, `ondelete=SET NULL`:
  which draft made this tender (one draft = one tender).
- `source` text/enum `generated | uploaded`, not null, default `uploaded`
  (existing tenders become `uploaded`).

Update `app/models/tender.py`, the schemas (`TenderRead` gets `source`, `draft_id`,
draft version info), and the frontend types.

## Storage: no copies (one file, two users)

Do **not** copy the generated files into `tenders/<id>/tender/`. The tender's `documents` rows
point to the draft's own files in SeaweedFS:

```
documents row (tender T, doc_type dtp)
    storage_key = "tender-drafts/<draft-id>/v2/final/dtp.pdf"   <- same file the draft uses
```

So each generated file is stored once. (`documents.storage_key` is unique per row; the draft
keys are not in any other documents row, so this is allowed.)

Rules that make this safe:

- Deleting a tender document whose key starts with `tender-drafts/` removes only the database
  row, **never** the stored file (the draft still owns it). Check every `storage.delete` call
  (`api/routes/tenders.py`, scripts) for this.
- Approved `final/` files are never deleted: they are the official record.
- Before deleting any draft file, check that no `documents` row points to it.

Old previews also take space (about 5 MB per Generate: dtp 4.3 MB, notice 0.4 MB, boq 0.3 MB).
Keep only the **latest preview** and the **final** files of a draft. Delete older preview files
when a new version is generated (unless a documents row points to them). Their values stay in
`tender_draft_versions`, and generation is exact, so an old preview can be made again on
request if someone opens it in History.

## Step 2: on Generate, create or update the tender

Where: `backend/app/services/tender_drafts.py`, `make_version` (Generate). Do it in the same
database transaction as the version, so a tender never exists without its files or the
reverse. Write storage first, then the rows (an unused file is harmless; a row pointing to a
missing file is not), as `document_upload.store_upload` does.

### Tender values come from the draft's values (no AI)

| Tender column        | Draft value                                                        |
|----------------------|--------------------------------------------------------------------|
| `reference_no`       | `estimate_no` (e.g. OW/MH/RB/7046/2026-27)                         |
| `title`              | `name_of_work`                                                     |
| `estimated_cost`     | `estimated_cost`                                                   |
| `emd_amount`         | `emd`                                                              |
| `bid_submission_end` | `bid_end` (datetime, Indian time)                                  |
| `completion_months`  | `completion_period`: "6 Months" -> 6, "180 Days" -> 6, "1 Year" -> 12 |
| `department_id`      | the draft's department                                             |
| `work_category`      | `pwd_electrical`                                                   |
| `details` (JSONB)    | class_of_contractor, tender_fee, security_deposit, sd_initial, sd_from_bills, bid_start, prebid, opening_at, opening_place, notice_no, financial_year, template_key |
| `source`             | `generated`                                                        |
| `draft_id`           | the draft                                                          |

Field names differ by division template (`domain/tender_templates/*/template.yaml`); check each
template has these names, or map per template.

If a required value is missing (estimated cost, name of work, estimate number), do not create
the tender; the draft page says which value is needed.

### Files

- Do not store the files again (see "Storage: no copies" above).
- One `documents` row per file: `doc_type` = `dtp`, `nit` (notice) or `boq`;
  `storage_key` = the draft's key; filename (e.g. `dtp.pdf`), content type, size and sha256
  computed from `made.files` (already in memory in `make_version`).
- Start the same job an upload starts (`document.inspect`), so they go through the same
  check, reading and checklist steps as uploaded tender files. Enqueue only after commit.
- Audit: `tender.created` with `source=generated`, draft id and version.

### Same reference already used

If a tender with the same `reference_no` exists and is not linked to this draft (e.g. someone
uploaded it by hand): do not create a duplicate. The draft page shows "A tender with this
reference already exists" with a link.

## Step 3: Generate again, and Approve (same draft)

- **Generate again** (e.g. after correcting the cost): update the **same** tender's values;
  point its generated documents to the new version's files (replace the old rows; the old
  preview files are cleaned up as in "Storage: no copies"); mark the checklist as needing a new reading (documents changed).
  Do not touch documents the officer added by hand (e.g. a corrigendum), or bids.
- **Approve** (`approve_version`): the tender's documents are pointed to the final files
  (no watermark) instead of the previews. The tender page shows "Approved version N".
- If the tender already has bids under evaluation, still update, but show the officer a
  warning that the tender papers changed.

## Step 4: screens (frontend)

- **Tenders list** (`frontend/src/app/[lang]/officer/tenders/page.tsx`): a "Came from"
  label (Generated / Uploaded) and a filter All / Generated / Uploaded.
- **Tender page**: "Made from draft: <template name>, version N - Open draft". Documents show
  as for uploads, with a **Preview** badge until the draft is approved.
- **Draft page** (`frontend/src/app/[lang]/officer/drafts/[id]/page.tsx`): after Generate,
  "Added to Tenders: Open tender".
- All new text in English and Marathi (`frontend/src/i18n/dictionaries/en.json`, `mr.json`).

## Step 5: tests (backend)

- Generate: one tender created, 3 documents, values match the draft.
- Generate again: same tender, files replaced, no duplicate.
- Two different drafts: two different tenders.
- Approve: the tender's documents point to the final files.
- No copies: each generated file is stored once; tender documents use the draft's keys.
- Deleting a tender document never deletes a `tender-drafts/` file.
- A new Generate deletes the older preview files, but never one a document points to, and
  never a final file.
- Same reference already used: no duplicate, clear message.
- Completion period text converted correctly (days, months, years).
- Missing required value: no tender, clear message.
- Run the full tests, mypy, ruff and the frontend type check.

## Existing data

The South Mumbai draft already generated (draft `b9d47a78-98e3-4a4b-b392-c0fac9bfd949`, v1)
can be added to Tenders once with a small script.

## Not affected

- Uploaded tenders, bidder uploads, verification, results.
- AI cost: nothing extra (tender values come from the draft, not from reading the DTP).

## Later: checklist from the draft's values

For a generated tender the estimated cost, EMD, class and fee are already known exactly, so the
checklist can take them from the draft instead of AI reading the DTP.

## Later: "Upload tender" button in Tenders

A button next to "Create a tender": the officer uploads the tender files (DTP, notice,
corrigendum, BOQ) and picks each file's type; the system creates the tender, reads its details
from the files (BOQ total read by Python, the rest from the one reading that already makes the
checklist), and the officer only checks and corrects them. Labelled "Uploaded" in the list.
