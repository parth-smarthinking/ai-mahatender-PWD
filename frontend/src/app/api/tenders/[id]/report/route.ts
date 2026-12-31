/*
  POST /api/tenders/{id}/report: makes the technical evaluation report (PDF) and returns it for
  download. Nothing is stored. FastAPI checks that the user is a tender officer or admin with
  access to the tender, and audits each report made; this only adds the login.
*/

import { ApiError, apiRaw } from "@/lib/api";
import { getFreshToken } from "@/lib/auth";
import { isUuid } from "@/lib/tenders-api";

export async function POST(request: Request, ctx: RouteContext<"/api/tenders/[id]/report">) {
  const { id } = await ctx.params;
  const token = await getFreshToken();
  if (!token) return Response.json({ detail: "Not signed in" }, { status: 401 });
  if (!isUuid(id)) return Response.json({ detail: "Not found" }, { status: 404 });
  try {
    const res = await apiRaw(`/tenders/${id}/evaluation/report`, {
      token,
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: await request.text(),
    });
    if (!res.ok) {
      // The backend's own message (e.g. "This tender has no bids to report"), for the form
      let detail = res.statusText;
      try {
        const data = await res.json();
        detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      } catch {
        /* body was not JSON */
      }
      return Response.json({ detail }, { status: res.status });
    }
    const headers = new Headers();
    for (const h of ["content-type", "content-length", "content-disposition", "x-content-type-options"]) {
      const v = res.headers.get(h);
      if (v) headers.set(h, v);
    }
    headers.set("Cache-Control", "private, no-store");
    return new Response(res.body, { status: 200, headers });
  } catch (err) {
    if (err instanceof ApiError) return Response.json({ detail: "Backend not reachable" }, { status: 502 });
    throw err;
  }
}
