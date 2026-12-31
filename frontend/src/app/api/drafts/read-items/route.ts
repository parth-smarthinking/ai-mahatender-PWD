/*
  POST /api/drafts/read-items: the officer's estimate in Excel -> rows for the Schedule B table.
  We forward the file to FastAPI with the login token. Nothing is stored or saved there: the
  rows come back to the form, and the officer checks and saves them like typed ones.
*/

import { ApiError, apiRaw } from "@/lib/api";
import { getFreshToken } from "@/lib/auth";

const MAX_BYTES = 10 * 1024 * 1024;

export async function POST(request: Request) {
  if (!(await getFreshToken())) return Response.json({ detail: "Not signed in" }, { status: 401 });

  const form = await request.formData();
  const file = form.get("file");
  if (!(file instanceof File) || file.size === 0) return Response.json({ detail: "The file is empty" }, { status: 400 });
  if (file.size > MAX_BYTES) return Response.json({ detail: "The file is larger than 10 MB" }, { status: 413 });

  const outgoing = new FormData();
  outgoing.append("file", file, file.name);
  const token = await getFreshToken(); // asked again: a slow upload can outlast the token
  try {
    const res = await apiRaw("/tender-drafts/read-items", { method: "POST", body: outgoing, token });
    return new Response(res.body, { status: res.status, headers: { "Content-Type": "application/json" } });
  } catch (err) {
    if (err instanceof ApiError) return Response.json({ detail: err.detail }, { status: 502 });
    throw err;
  }
}
