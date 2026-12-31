/*
  GET /api/session: renews the sign-in if it is due, and says in how many seconds it is due
  again. Called by KeepSignedIn while the officer works on a page.
*/

import { getFreshToken } from "@/lib/auth";
import { renewIn } from "@/lib/session-tokens";

export async function GET() {
  const token = await getFreshToken();
  return Response.json({ renewIn: renewIn(token) }, { status: token ? 200 : 401, headers: { "Cache-Control": "private, no-store" } });
}
