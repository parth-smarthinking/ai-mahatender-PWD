// GET: where the words the AI read are on the document's pages (for the yellow marks).

import { forwardJson } from "@/lib/forward-json";

export async function GET(_request: Request, ctx: RouteContext<"/api/documents/[id]/highlights">) {
  const { id } = await ctx.params;
  return forwardJson(`/documents/${id}/highlights`, [id]);
}
