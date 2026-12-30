/*
  GET /api/documents/{id}/pages/{page}: one page of a document as a picture. FastAPI checks the
  user's access and writes an audit entry.
*/

import { ApiError, apiRaw } from "@/lib/api";
import { getFreshToken } from "@/lib/auth";
import { isUuid } from "@/lib/tenders-api";

export async function GET(_request: Request, ctx: RouteContext<"/api/documents/[id]/pages/[page]">) {
  const { id, page } = await ctx.params;
  const token = await getFreshToken();
  if (!token) return new Response("Not signed in", { status: 401 });
  if (!isUuid(id) || !/^[1-9]\d{0,4}$/.test(page)) return new Response("Not found", { status: 404 });
  try {
    const res = await apiRaw(`/documents/${id}/pages/${page}`, { token });
    if (!res.ok) return new Response(res.statusText, { status: res.status });
    const headers = new Headers({ "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff" });
    headers.set("Content-Type", res.headers.get("content-type") ?? "image/jpeg");
    return new Response(res.body, { status: 200, headers });
  } catch (err) {
    if (err instanceof ApiError) return new Response("Backend not reachable", { status: 502 });
    throw err;
  }
}
