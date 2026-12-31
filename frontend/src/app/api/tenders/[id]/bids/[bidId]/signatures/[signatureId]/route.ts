/*
  GET /api/tenders/{id}/bids/{bidId}/signatures/{signatureId}: the picture of one signature, cut
  from its page. FastAPI checks the user's access.
*/

import { ApiError, apiRaw } from "@/lib/api";
import { getFreshToken } from "@/lib/auth";
import { isUuid } from "@/lib/tenders-api";

export async function GET(_request: Request, ctx: RouteContext<"/api/tenders/[id]/bids/[bidId]/signatures/[signatureId]">) {
  const { id, bidId, signatureId } = await ctx.params;
  const token = await getFreshToken();
  if (!token) return new Response("Not signed in", { status: 401 });
  if (![id, bidId, signatureId].every(isUuid)) return new Response("Not found", { status: 404 });
  try {
    const res = await apiRaw(`/tenders/${id}/bids/${bidId}/signatures/${signatureId}/picture`, { token });
    if (!res.ok) return new Response(res.statusText, { status: res.status });
    return new Response(res.body, {
      status: 200,
      headers: { "Content-Type": "image/jpeg", "Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff" },
    });
  } catch (err) {
    if (err instanceof ApiError) return new Response("Backend not reachable", { status: 502 });
    throw err;
  }
}
