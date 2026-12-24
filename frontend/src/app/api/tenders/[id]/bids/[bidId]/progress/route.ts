// GET: how far the work on one bidder's files is. The live checklist asks this every 1.5 seconds.

import { forwardJson } from "@/lib/forward-json";

export async function GET(_request: Request, ctx: RouteContext<"/api/tenders/[id]/bids/[bidId]/progress">) {
  const { id, bidId } = await ctx.params;
  return forwardJson(`/tenders/${id}/bids/${bidId}/progress`, [id, bidId]);
}
