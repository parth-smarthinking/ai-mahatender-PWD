/*
  GET /api/jobs/{id}: progress of a background job (forwarded to FastAPI with the token).
  The upload widget polls this every second until the job has succeeded or failed.
*/

import { ApiError, apiRaw } from "@/lib/api";
import { getFreshToken } from "@/lib/auth";
import { isUuid } from "@/lib/tenders-api";

export async function GET(_request: Request, ctx: RouteContext<"/api/jobs/[id]">) {
  const { id } = await ctx.params;
  const token = await getFreshToken();
  if (!token) return Response.json({ detail: "Not signed in" }, { status: 401 });
  if (!isUuid(id)) return Response.json({ detail: "Not found" }, { status: 404 });
  try {
    const res = await apiRaw(`/jobs/${id}`, { token });
    return new Response(res.body, { status: res.status, headers: { "Content-Type": "application/json" } });
  } catch (err) {
    if (err instanceof ApiError) return Response.json({ detail: err.detail }, { status: 502 });
    throw err;
  }
}
