# Bidder pages (switched off)

The pilot is **officer-only** for now, so the bidder side is parked here.

A folder whose name starts with `_` is a *private folder* in the Next.js App Router: the
files stay in the project (and are still type-checked), but no URL is made for them, so
`/en/bidder/...` is a 404.

Other places switched off are marked `BIDDER SWITCHED OFF` (search for it):

- `app/[lang]/page.tsx`: the bidder card on the welcome page
- `lib/auth-actions.ts`: bidder accounts are refused at sign-in
- `lib/auth.ts`: `homeFor` (a bidder has no area to go to)
- `proxy.ts`: `/bidder` is no longer a protected area
- `app/api/uploads/route.ts`: pre-check uploads are not accepted

To bring it back: rename this folder to `bidder`, swap `IdParams` back to `PageProps<...>`
in the two `[id]` pages if you like, and undo each `BIDDER SWITCHED OFF` change.
Still kept and unused meanwhile: `lib/bidder-api.ts`, `lib/bidder-actions.ts`,
`components/precheck/`, `components/tender-search.tsx`, and the bidder texts in the dictionaries.
