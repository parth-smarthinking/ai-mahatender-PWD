import "server-only";

/*
  Price evaluation from the backend.
    GET /dashboard/prices        the list: how far each tender is, and L1 once it is ranked
    GET /tenders/{id}/price      one tender's price sheet: the BOQ items, each qualified
                                 bidder's rates and total, and the ranking
  Rank, distance and "unusually low" are worked out by the backend (app/modules/pricing).
  Changes (upload a BOQ, rank, re-open, download the comparative statement) go through
  /api/tenders/{id}/price/... from the browser (features/pricing/components).
*/

import { cache } from "react";

import { apiFetch } from "@/lib/api";
import { getToken } from "@/lib/auth";

export type PriceStage = "technical" | "prices" | "awarded";

export interface PriceTender {
  id: string;
  reference_no: string;
  title: string;
  estimated_cost: string;
  stage: PriceStage;
  bidders: number;
  qualified: number;
  undecided: number; // without a final result that stands
  boqs: number; // priced BOQs uploaded
  stale: boolean; // the technical results changed after ranking
  lowest: { company: string; total: string; percent: string | null; unusually_low: boolean }[];
}

export interface PriceQuery {
  search?: string;
  stage?: string;
  region?: string;
  created_from?: string;
  created_to?: string;
}

/** One page of the tenders whose bids are compared: by stage, then the closing date. */
export async function getPriceTenders(query: PriceQuery, limit: number, offset: number) {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  for (const [name, value] of Object.entries(query)) if (value) params.set(name, value);
  return apiFetch<{ items: PriceTender[]; total: number }>(`/dashboard/prices?${params}`, { token: await getToken() });
}

export interface PriceBidder {
  bid_id: string;
  company: string;
  official_bid_id: string | null;
  total: string | null; // decimal as text
  file: string | null;
  rates: (string | null)[]; // one per item of the sheet
}

export interface PriceRank {
  bid_id: string;
  company: string;
  rank: number; // 1 = L1
  tie: boolean;
  label: string; // "L1", "L1 (tie)", ...
  total: string;
  percent: string | null; // against the estimated cost: "-12.1" = 12.1% below it
  over_lowest: string;
  unusually_low: boolean;
}

export type Blocker = "verify_again" | "open_results" | "none_qualified" | "boq_missing";

export interface PriceState {
  items: { sl: string; description: string; qty: string | null; unit: string; estimated_rate: string | null }[];
  estimated_total: string | null;
  low_percent: string | null; // a rate further below the estimate than this is marked
  bidders: PriceBidder[];
  can_rank: boolean;
  rank_blocker_kind: Blocker | null;
  ranking: { at: string; by: string; stale: boolean; order: PriceRank[] } | null;
  comparative_at: string | null; // the last download of this ranking's statement
}

/** The price sheet of a tender that exists (the caller has checked). */
export const getPriceState = cache(async (tenderId: string) =>
  apiFetch<PriceState>(`/tenders/${tenderId}/price`, { token: await getToken() }),
);
