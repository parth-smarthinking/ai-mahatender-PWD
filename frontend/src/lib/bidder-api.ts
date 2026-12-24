import "server-only";

import { ApiError, apiFetch } from "./api";
import { getToken } from "./auth";

/*
  The bidder's side of the backend (feature B): their firm, published tenders and the
  private pre-submission check. Only the bidder role can call these, and a pre-check is
  visible only to users of the same firm: officers never see it.
*/

export interface Company {
  id: string;
  name: string;
  pan: string | null;
  gstin: string | null;
}

export interface BidderTender {
  id: string;
  reference_no: string;
  title: string;
  work_category: string;
  estimated_cost: string; // decimal text, exact rupees
  emd_amount: string | null;
  bid_submission_end: string | null;
  completion_months: number | null;
}

export interface BidderCriterion {
  code: string;
  title: string;
  thresholds: Record<string, unknown>;
  documents_needed: string[];
}

export interface BidderTenderDetail extends BidderTender {
  criteria: BidderCriterion[];
  criteria_source: "tender" | "template"; // set by the officer, or the standard rules
}

export type Overall = "READY" | "CHECK_NEEDED" | "FIX_NEEDED" | "STILL_READING";

export interface PrecheckFlag {
  code: string; // stable: EXPIRED_BEFORE_BID_END, BLURRY_SCAN, ... (translated on our side)
  advice: string; // English advice from the backend
}

export interface PrecheckResult {
  overall?: Overall; // missing until the first run
  criteria?: {
    code: string;
    title: string;
    status: string; // MET | NOT_MET | UNCLEAR
    reason: string;
    evidence: { document_id: string; filename?: string; page?: number | null; quote?: string | null }[];
  }[];
  documents?: { document_id: string; filename: string; doc_type: string | null; status: string; flags: PrecheckFlag[] }[];
  missing_documents?: string[];
  still_reading?: string[];
  criteria_source?: "tender" | "template";
}

export interface Precheck {
  id: string;
  tender_id: string;
  tender_reference: string;
  checked_at: string | null;
  result: PrecheckResult;
  files: { document_id: string; filename: string; doc_type: string | null; status: string }[];
}

const token = async () => ({ token: await getToken() });

/** My firm, or null if this account has no firm yet (the backend answers 409). */
export async function getMyCompany(): Promise<Company | null> {
  try {
    return await apiFetch<Company>("/bidder/company", await token());
  } catch (err) {
    if (err instanceof ApiError && err.status === 409) return null;
    throw err;
  }
}

/** Published tenders only: drafts and closed tenders are not shown to bidders. */
export async function listPublishedTenders(): Promise<BidderTender[]> {
  return apiFetch<BidderTender[]>("/bidder/tenders", await token());
}

export async function getPublishedTender(id: string): Promise<BidderTenderDetail | undefined> {
  try {
    return await apiFetch<BidderTenderDetail>(`/bidder/tenders/${id}`, await token());
  } catch (err) {
    if (err instanceof ApiError && (err.status === 404 || err.status === 422)) return undefined;
    throw err;
  }
}

export async function listPrechecks(): Promise<Precheck[]> {
  try {
    return await apiFetch<Precheck[]>("/bidder/prechecks", await token());
  } catch (err) {
    if (err instanceof ApiError && err.status === 409) return []; // no firm yet
    throw err;
  }
}

export async function getPrecheck(id: string): Promise<Precheck | undefined> {
  try {
    return await apiFetch<Precheck>(`/bidder/prechecks/${id}`, await token());
  } catch (err) {
    if (err instanceof ApiError && [404, 409, 422].includes(err.status)) return undefined;
    throw err;
  }
}
