# Backend architecture work

Keep architecture refactors in this repository backend-only while the frontend is being redesigned. Edit the frontend only when the user explicitly authorizes frontend changes.

## Where code goes

- A router speaks HTTP and nothing else. The feature's service does the work: its transaction, audit entry and jobs. It refuses with an exception from `app/core/problems.py`, never `HTTPException`.
- Commit first, then `queue.enqueue(job.id)`. The job row is saved in the same transaction as the change.
- A job kind, its payload keys and the message `jobs.run` are stored outside the code. Never rename one. A feature registers its handler, and what a failure means for its own rows, in `app/workers/registry.py`.
- Whether a technical result still stands is decided only in `app/modules/evaluation/validity.py`; rank and money only in `app/modules/pricing/`.
- Lock the tender (`app/modules/tenders/locking.py`) before changing it, its checklist, bids or prices.
- Files named in `READING_CODE` or `CHECKING_CODE` are part of the key of every saved AI reading. Moving one is free; any other edit means that files are read and paid for again.
- The text of a DTP is in the `clauses` table, never in code; a division's numbers, offices and fields are in `domain/tender_templates/<division>/`. Every generated version keeps the clauses it printed, so approve from those, never from the table.
- The rules above are tested: `test_architecture.py`, `test_contracts.py`, `test_code_version.py`.
