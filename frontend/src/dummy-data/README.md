# Dummy data

Fake data that lets every page work before the backend exists.

- Everything here is **fictional**. Officers never see it: their pages are live.
- Pages never import from this folder. They call `src/lib/data.ts`, which reads from here today
  and will call the FastAPI backend later. **Only `lib/data.ts` changes when we connect.**
- Text a user reads (criteria, AI reasons, help answers) is stored in both languages as
  `{ en, mr }`. Names of works and companies stay as written in the documents.
- Interactive actions (accept/override, clarification sent, precheck, chat) keep their state in
  the browser only and reset on reload. The backend will save them.

| File | What it holds | Replaced later by (backend step) |
|---|---|---|
| `types.ts` | Shapes of all data | Pydantic schemas (2–7) |
| `bidder.ts` | Demo bidder profile, document vault, pre-submission check result | eligibility + precheck APIs (9–10) |
| `help.ts` | Help desk questions and answers | help desk RAG (12) |
