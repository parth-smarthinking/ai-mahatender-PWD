/*
  POST /api/tenders/upload   "Upload tender": a tender from its papers alone

  The browser sends the files (dtp, notice, boq). We forward them to FastAPI with the login
  token (an httpOnly cookie only the server can read); FastAPI reads the tender's details from
  them and creates the tender. Its answer goes straight back to the browser.
  The officer may also type any of the details; typed values are used instead of the files'.
*/

import { ApiError, apiRaw } from "@/lib/api";
import { getToken } from "@/lib/auth";

const FILES = ["dtp", "notice", "boq"] as const;
const FIELDS = [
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
  const token = await getToken();
  if (!token) return Response.json({ detail: "Not signed in" }, { status: 401 });

  const form = await request.formData();
  const outgoing = new FormData();
  for (const name of FILES) {
    const file = form.get(name);
    if (file instanceof File && file.size > 0) outgoing.append(name, file, file.name);
  }
  for (const name of FIELDS) {
    const value = String(form.get(name) ?? "").trim();
    if (value) outgoing.append(name, value);
  }

  try {
    const res = await apiRaw("/tenders/upload", { method: "POST", body: outgoing, token });
    return new Response(res.body, { status: res.status, headers: { "Content-Type": "application/json" } });
  } catch (err) {
    if (err instanceof ApiError) return Response.json({ detail: err.detail }, { status: 502 });
    throw err;
  }
}
