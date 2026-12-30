/*
  POST /api/tenders/read-papers   "Upload tender", first step

  The browser sends the files the officer added. FastAPI answers with what each file contains
  and the tender's details found in them. Nothing is saved.
*/

import { ApiError, apiRaw } from "@/lib/api";
import { getFreshToken } from "@/lib/auth";

export async function POST(request: Request) {
  if (!(await getFreshToken())) return Response.json({ detail: "Not signed in" }, { status: 401 });

  const form = await request.formData();
  const outgoing = new FormData();
  for (const file of form.getAll("files")) {
    if (file instanceof File) outgoing.append("files", file, file.name);
  }
  const token = await getFreshToken(); // asked again: a slow upload can outlast the token
  try {
    const res = await apiRaw("/tenders/read-papers", { method: "POST", body: outgoing, token });
    return new Response(res.body, { status: res.status, headers: { "Content-Type": "application/json" } });
  } catch (err) {
    if (err instanceof ApiError) return Response.json({ detail: err.detail }, { status: 502 });
    throw err;
  }
}
