# Dummy data

Fake data that lets every page work before the backend exists.

- Everything here is **fictional**. The main tender `PWDE-2026-001` and its five bidders match
  the synthetic test set in `samples/` (step 0), so numbers agree with the golden answers.
- Pages never import from this folder. They call `src/lib/data.ts`, which reads from here today
  and will call the FastAPI backend later. **Only `lib/data.ts` changes when we connect.**
- Text a user reads (criteria, AI reasons, help answers) is stored in both languages as
  `{ en, mr }`. Names of works and companies stay as written in the documents.
- Interactive actions (accept/override, clarification sent, precheck, chat) keep their state in
  the browser only and reset on reload. The backend will save them.

| File | What it holds | Replaced later by (backend step) |
|---|---|---|
| `types.ts` | Shapes of all data | Pydantic schemas (2–7) |
| `tenders.ts` | All tenders of the PWD Electrical Division, Nashik | `GET /api/v1/tenders` (4) |
| `pwde-2026-001.ts` | Criteria, bids, documents, AI results, BOQ for the main tender | evaluation APIs (5–7) |
| `bidder.ts` | Demo bidder profile, document vault, pre-submission check result | eligibility + precheck APIs (9–10) |
| `nit.ts` | Work types and example clauses for the NIT drafting assistant | NIT APIs (13) |
| `help.ts` | Help desk questions and answers | help desk RAG (12) |
