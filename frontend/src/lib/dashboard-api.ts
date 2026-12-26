import "server-only";

import { cache } from "react";

import { apiFetch } from "./api";
import { getToken } from "./auth";

/*
  The officer's overview (backend: app/modules/dashboard). Each number is counted by the
  database, so a page needs one small request for it, however many tenders there are.
  Only the user's own department is in it.
*/

export type Stage = "drafting" | "bids_open" | "technical" | "prices" | "awarded";

export interface Summary {
  active_tenders: number;
  bids: { total: number; qualified: number };
  attention: number;
  attention_since: string | null;
}

export interface AttentionItem {
  kind: "verify_again" | "decide" | "low_price" | "upload_boq" | "letter_failed";
  tender_id: string;
  reference_no: string;
  bid_id: string;
  company: string;
  undecided: number | null;
  missing: number | null;
  names: string[];
  since: string | null;
  percent_below: string | null;
}

export type TenderState = "draft" | "published" | "bid_closed" | "under_evaluation" | "evaluated" | "awarded" | "cancelled";

export interface TenderOverview {
  id: string;
  reference_no: string;
  title: string;
  state: TenderState;
  source: "uploaded" | "generated";
  estimated_cost: string;
  bid_submission_end: string | null;
  bids: { total: number };
  so_far: { qualified: number; to_check: number; not_met: number; unchecked: number };
}

export interface PipelineStage {
  stage: Stage;
  total: number;
  newest: { id: string; reference: string | null; title: string | null }[];
}

export interface ImportantDate {
  kind: "shortfall_reply" | "bid_end" | "prebid" | "opening" | "technical_opening" | "price_opening";
  on: string; // YYYY-MM-DD, in India
  at: string | null;
  days_left: number;
  is_new: boolean;
  tender_id: string;
  reference_no: string;
  title: string;
  bid_id: string | null;
  company: string | null;
}

export interface ActivityItem {
  kind:
    | "tender_added"
    | "ai_read"
    | "checklist_confirmed"
    | "shortfall_sent"
    | "finalized"
    | "boq_uploaded"
    | "ranked"
    | "report_made"
    | "draft_saved"
    | "draft_approved";
  at: string;
  by: string | null;
  by_me: boolean;
  reference_no: string | null;
  company: string | null;
  notice_no: string | null;
  number: number | null;
  status: string | null;
}

const get = async <T,>(path: string): Promise<T> => apiFetch<T>(`/dashboard${path}`, { token: await getToken() });

export const getSummary = () => get<Summary>("/summary");
export const getAttention = async () => (await get<{ items: AttentionItem[] }>("/attention?limit=50")).items;
export const getDates = async () => (await get<{ items: ImportantDate[] }>("/dates?days=21")).items;
export const getActivity = async () => (await get<{ items: ActivityItem[] }>("/activity?limit=4")).items;

/** Tenders in their technical evaluation that have bids, the newest first. */
export async function getUnderEvaluation(most = 5): Promise<TenderOverview[]> {
  const { items } = await get<{ items: TenderOverview[] }>("/tenders?stage=technical&limit=20");
  return items.filter((tender) => tender.bids.total > 0).slice(0, most);
}

/** One request for a page: the side panel shows a number of it, the home all of it. */
export const getPipeline = cache(async () => (await get<{ stages: PipelineStage[] }>("/pipeline?newest=2")).stages);

/** One tender with its state and its bids by result; the caller has checked that it exists. */
export const getTenderOverview = cache(async (id: string) => get<TenderOverview>(`/tenders/${id}`));

export interface TenderQuery {
  search?: string;
  state?: string;
  source?: string;
  region?: string;
  created_from?: string;
  created_to?: string;
}

/** One page of the register, by the closing date. */
export async function getRegister(query: TenderQuery, limit: number, offset: number) {
  const params = new URLSearchParams({ sort: "bid_end", limit: String(limit), offset: String(offset) });
  for (const [name, value] of Object.entries(query)) if (value) params.set(name, value);
  return get<{ items: TenderOverview[]; total: number }>(`/tenders?${params}`);
}
