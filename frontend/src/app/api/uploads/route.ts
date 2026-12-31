/*
  POST /api/uploads  (a Next.js Route Handler: a small server endpoint in our own app)

  The browser sends the file here; we forward it to FastAPI with the login token, which only
  the server can read (httpOnly cookie). FastAPI does all the real checks (file type from its
  bytes, size, permissions) and starts the background "inspect" job.

  Form fields: file, docType (optional), and either
    tenderId + bidId (optional)   officer: a tender or bid document
    // precheckId                 bidder: a file for their private pre-submission check
    //                            (BIDDER SWITCHED OFF: officer-only pilot, see app/[lang]/_bidder)
*/

import { ApiError, apiRaw } from "@/lib/api";
import { getFreshToken } from "@/lib/auth";
import { isUuid } from "@/lib/tenders-api";

export async function POST(request: Request) {
  if (!(await getFreshToken())) return Response.json({ detail: "Not signed in" }, { status: 401 });

  const form = await request.formData();
  const file = form.get("file");
  const tenderId = String(form.get("tenderId") ?? "");
  const bidId = String(form.get("bidId") ?? "");
  // BIDDER SWITCHED OFF: pre-check uploads are not accepted while the pilot is officer-only.
  // const precheckId = String(form.get("precheckId") ?? "");
  const precheckId = "";
  const docType = String(form.get("docType") ?? "");
  const shortfall = form.get("shortfall") === "1"; // a remaining document of a shortfall
  const target = precheckId ? isUuid(precheckId) : isUuid(tenderId) && (!bidId || isUuid(bidId));
  if (!(file instanceof File) || !target) {
    return Response.json({ detail: "Bad request" }, { status: 400 });
  }

  const outgoing = new FormData();
  outgoing.append("file", file, file.name);
  if (docType) outgoing.append("doc_type", docType);
  const item = String(form.get("item") ?? "");
  if (shortfall && /^\d{1,2}$/.test(item)) outgoing.append("item", item);

  const path = precheckId
    ? `/bidder/prechecks/${precheckId}/documents`
    : bidId
      ? `/tenders/${tenderId}/bids/${bidId}/${shortfall ? "shortfall/documents" : "documents"}`
      : `/tenders/${tenderId}/documents`;
  const token = await getFreshToken(); // asked again: a slow upload can outlast the token
  try {
    const res = await apiRaw(path, { method: "POST", body: outgoing, token });
    // Pass FastAPI's answer (success, or its error message) straight back to the browser
    return new Response(res.body, { status: res.status, headers: { "Content-Type": "application/json" } });
  } catch (err) {
    if (err instanceof ApiError) return Response.json({ detail: err.detail }, { status: 502 });
    throw err;
  }
}
