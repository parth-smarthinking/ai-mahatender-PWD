/*
  The shortfall letter as Word or PDF (?format=docx|pdf). POST: from what is ticked in the
  popup, changing nothing. GET: the letter of the saved shortfall. FastAPI checks the role and
  the access; this only adds the login.
*/

import { ApiError, apiRaw } from "@/lib/api";
import { getFreshToken } from "@/lib/auth";
import { isUuid } from "@/lib/tenders-api";

type Context = RouteContext<"/api/tenders/[id]/bids/[bidId]/shortfall/letter">;

async function letter(request: Request, ctx: Context, init: RequestInit) {
  const { id, bidId } = await ctx.params;
  const token = await getFreshToken();
  if (!token) return Response.json({ detail: "Not signed in" }, { status: 401 });
  if (!isUuid(id) || !isUuid(bidId)) return Response.json({ detail: "Not found" }, { status: 404 });
  const format = new URL(request.url).searchParams.get("format") === "pdf" ? "pdf" : "docx";
  try {
    const res = await apiRaw(`/tenders/${id}/bids/${bidId}/shortfall/letter?format=${format}`, { token, ...init });
    if (!res.ok) {
      const data = await res.json().catch(() => null);
      const detail = typeof data?.detail === "string" ? data.detail : res.statusText;
      return Response.json({ detail }, { status: res.status });
    }
    const headers = new Headers({ "Cache-Control": "private, no-store" });
    for (const h of ["content-type", "content-length", "content-disposition", "x-content-type-options"]) {
      const v = res.headers.get(h);
      if (v) headers.set(h, v);
    }
    return new Response(res.body, { status: 200, headers });
  } catch (err) {
    if (err instanceof ApiError) return Response.json({ detail: "Backend not reachable" }, { status: 502 });
    throw err;
  }
}

export async function POST(request: Request, ctx: Context) {
  return letter(request, ctx, { method: "POST", headers: { "Content-Type": "application/json" }, body: await request.text() });
}

export async function GET(request: Request, ctx: Context) {
  return letter(request, ctx, {});
}
