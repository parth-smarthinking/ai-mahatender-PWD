import "server-only";

/*
  The price sheet of one tender (GET /tenders/{id}/price): the BOQ items, each qualified
  bidder's priced BOQ total, and the ranking once the officer ranks. Changes (upload a BOQ,
  rank, re-open, download the comparative statement) go through /api/tenders/{id}/price/...
  from the browser (components/price).
*/

import { apiFetch } from "./api";
import { getToken } from "./auth";

export interface PriceBidder {
  bid_id: string;
  company: string;
  official_bid_id: string | null;
  gstin: string | null;
  total: string | null; // decimal as text
  file: string | null;
  uploaded_by: string | null;
  uploaded_at: string | null;
}

export interface PriceRank {
  bid_id: string;
  company: string;
  rank: number; // 1 = L1
  tie: boolean;
  label: string; // "L1", "L1 (tie)", ...
  total: string;
}

export interface PriceState {
  items: { sl: string; description: string; qty: string | null; unit: string; estimated_rate: string | null }[];
  estimated_total: string | null;
  bidders: PriceBidder[];
  can_rank: boolean;
  rank_blocker: string | null;
  ranking: { at: string; by: string; stale: boolean; order: PriceRank[] } | null;
}

/** The tender's price sheet, or undefined when it can't be read (no access, backend down). */
export async function getPriceState(tenderId: string): Promise<PriceState | undefined> {
  try {
    return await apiFetch<PriceState>(`/tenders/${tenderId}/price`, { token: await getToken() });
  } catch {
    return undefined;
  }
}
