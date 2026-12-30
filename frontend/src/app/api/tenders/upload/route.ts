/*
  POST /api/tenders/upload   "Upload tender": a tender from its papers

  The browser sends the files, what each one contains ("kinds", in the same order), and the
  details the officer has checked. We forward them to FastAPI with the login token (an httpOnly
  cookie only the server can read); its answer goes straight back to the browser.
*/

import { ApiError, apiRaw } from "@/lib/api";
import { getFreshToken } from "@/lib/auth";

const FIELDS = [
  "reviewed",
  "reference_no",
  "title",
  "estimated_cost",
  "emd_amount",
  "bid_submission_end",
  "completion_months",
  "department_id",
  "region",
] as const;

export async function POST(request: Request) {
  if (!(await getFreshToken())) return Response.json({ detail: "Not signed in" }, { status: 401 });

  const form = await request.formData();
  const outgoing = new FormData();
  for (const file of form.getAll("files")) {
    if (file instanceof File) outgoing.append("files", file, file.name);
  }
  for (const kinds of form.getAll("kinds")) outgoing.append("kinds", String(kinds));
  for (const name of FIELDS) {
    const value = String(form.get(name) ?? "").trim();
    if (value) outgoing.append(name, value);
  }

  const token = await getFreshToken(); // asked again: a slow upload can outlast the token
  try {
    const res = await apiRaw("/tenders/upload", { method: "POST", body: outgoing, token });
    return new Response(res.body, { status: res.status, headers: { "Content-Type": "application/json" } });
  } catch (err) {
    if (err instanceof ApiError) return Response.json({ detail: err.detail }, { status: 502 });
    throw err;
  }
}
