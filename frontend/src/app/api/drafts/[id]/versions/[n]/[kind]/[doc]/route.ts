/*
  GET /api/drafts/{id}/versions/{n}/{preview|download}/{dtp|notice|boq}
  Streams a generated document from FastAPI (feature D) to the browser.
  - preview:  the DTP or notice as a PDF stamped "DRAFT - NOT APPROVED". We send it "inline"
              so it shows inside the page's frame instead of downloading.
  - download: the final file, only after approval (the backend answers 409 before that).
              The filename (e.g. Notice32_dtp.pdf) comes from the backend.
              ?format=docx|pdf picks Word or PDF for the DTP and the notice (not the BOQ).
  The backend checks access and writes every download to the draft's history.
*/

import { ApiError, apiRaw } from "@/lib/api";
import { getFreshToken } from "@/lib/auth";
import { isUuid } from "@/lib/tenders-api";

const DOCS = ["dtp", "notice", "boq"];

export async function GET(request: Request, ctx: RouteContext<"/api/drafts/[id]/versions/[n]/[kind]/[doc]">) {
  const { id, n, kind, doc } = await ctx.params;
  const token = await getFreshToken();
  if (!token) return new Response("Not signed in", { status: 401 });
  if (!isUuid(id) || !/^\d{1,4}$/.test(n) || !["preview", "download"].includes(kind) || !DOCS.includes(doc)) {
    return new Response("Not found", { status: 404 });
  }
  const format = new URL(request.url).searchParams.get("format");
  if (format !== null && (kind !== "download" || doc === "boq" || !["docx", "pdf"].includes(format))) {
    return new Response("Not found", { status: 404 });
  }
  try {
    const res = await apiRaw(`/tender-drafts/${id}/versions/${n}/${kind}/${doc}${format ? `?format=${format}` : ""}`, { token });
    if (!res.ok) return new Response(res.statusText, { status: res.status });
    const headers = new Headers();
    for (const h of ["content-type", "content-length", "content-disposition"]) {
      const v = res.headers.get(h);
      if (v) headers.set(h, v);
    }
    if (kind === "preview") {
      headers.set("content-disposition", (headers.get("content-disposition") ?? "inline").replace(/^attachment/i, "inline"));
    }
    headers.set("Cache-Control", "private, no-store");
    return new Response(res.body, { status: 200, headers });
  } catch (err) {
    if (err instanceof ApiError) return new Response("Backend not reachable", { status: 502 });
    throw err;
  }
}
