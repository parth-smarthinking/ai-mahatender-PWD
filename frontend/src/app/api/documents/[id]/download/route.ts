/*
  GET /api/documents/{id}/download: streams a document from FastAPI to the browser.
  FastAPI checks the user's access and writes an audit entry for every download
  (bidder documents are confidential). We just pass the bytes through without
  holding the whole file in memory.
*/

import { ApiError, apiRaw } from "@/lib/api";
import { getFreshToken } from "@/lib/auth";
import { isUuid } from "@/lib/tenders-api";

export async function GET(request: Request, ctx: RouteContext<"/api/documents/[id]/download">) {
  const { id } = await ctx.params;
  const token = await getFreshToken();
  if (!token) return new Response("Not signed in", { status: 401 });
  if (!isUuid(id)) return new Response("Not found", { status: 404 });
  try {
    const view = new URL(request.url).searchParams.get("view") === "1" ? "?view=true" : "";
    const res = await apiRaw(`/documents/${id}/download${view}`, { token });
    if (!res.ok) return new Response(res.statusText, { status: res.status });
    const headers = new Headers();
    for (const h of ["content-type", "content-length", "content-disposition", "x-content-type-options"]) {
      const v = res.headers.get(h);
      if (v) headers.set(h, v);
    }
    headers.set("Cache-Control", "private, no-store");
    return new Response(res.body, { status: 200, headers });
  } catch (err) {
    if (err instanceof ApiError) return new Response("Backend not reachable", { status: 502 });
    throw err;
  }
}
