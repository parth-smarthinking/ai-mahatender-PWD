// GET ?page=4&words=...&value=...: where these words are on that page (for the yellow marks).

import type { NextRequest } from "next/server";

import { forwardJson } from "@/lib/forward-json";

export async function GET(request: NextRequest, ctx: RouteContext<"/api/documents/[id]/find">) {
  const { id } = await ctx.params;
  const asked = request.nextUrl.searchParams;
  const query = new URLSearchParams({ page: asked.get("page") ?? "1" });
  for (const name of ["words", "value"]) for (const text of asked.getAll(name)) query.append(name, text);
  return forwardJson(`/documents/${id}/find?${query}`, [id]);
}
