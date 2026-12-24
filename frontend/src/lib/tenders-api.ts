import "server-only";

import { ApiError, apiFetch } from "./api";
import { getToken } from "./auth";
import { isRegion, type Region } from "./regions";

/*
  Tenders, bids, documents and jobs from the backend (step 4).
  The backend sends money as text ("13454500.00", exact decimals); we convert it to a
  number only for display. The raw shapes stay here; pages get the cleaner "view" types.
*/

export type ApiTenderStatus =
  | "draft"
  | "published"
  | "bid_closed"
  | "under_evaluation"
  | "evaluated"
  | "awarded"
  | "cancelled";

/** Uploaded by an officer, or made by Create tender (one draft = one tender). */
export type TenderSource = "uploaded" | "generated";

export type DocumentStatus = "uploaded" | "processing" | "processed" | "failed";
export type JobStatus = "queued" | "running" | "succeeded" | "failed";

interface ApiTender {
  id: string;
  reference_no: string;
  title: string;
  work_category: string;
  status: ApiTenderStatus;
  estimated_cost: string;
  emd_amount: string | null;
  bid_submission_end: string | null;
  completion_months: number | null;
  region?: string | null;
  created_at: string;
  source?: TenderSource;
  draft_id?: string | null;
  details?: { from_draft?: { version?: number; approved?: boolean } };
}

interface ApiBid {
  id: string;
  company: { id: string; name: string; pan: string | null; gstin: string | null };
  official_bid_id: string | null;
  status: string;
  submitted_at: string | null;
  quoted_amount: string | null;
}

export interface DocumentQuality {
  readable?: boolean;
  pages?: number;
  needs_ocr?: boolean;
  problem?: "password_protected" | "corrupt";
  ai_status?: "queued" | "reading" | "failed" | "done" | "skipped";
  // The AI looking for the documents inside a merged PDF
  parts_status?: "queued" | "reading" | "failed" | "done" | "skipped";
  found_parts?: { doc_type: string; page_from: number; page_to: number; title: string }[];
  unread_pages?: number[];
  found_job?: string;
  identified_by_ai?: boolean; // until the officer saves the type or the pages
}

/** A value the AI read: text, a number, {fy: amount} (turnover), or a list of rows (works in hand). */
export type ExtractedValue =
  | string
  | number
  | null
  | Record<string, number | string | null>
  | Record<string, string | number | null>[];

/** One fact the AI read from a document, with its evidence (backend step 5). */
export interface ExtractedField {
  value: ExtractedValue;
  page: number | null;
  quote: string | null;
  corrected_from?: ExtractedValue; // an amount the AI wrote with a wrong digit, as it was before the correction
  confidence: number; // 0..1; below the backend's threshold it is listed in low_confidence_fields
}

export interface Extraction {
  doc_type: string;
  classification: { as: string; confidence: number; reason: string };
  fields: Record<string, ExtractedField>;
  issues: string[];
  low_confidence_fields: string[];
  pages: { number: number; source: "text" | "image" }[];
  ai: { models: string[]; input_tokens: number; output_tokens: number };
}

export interface ApiDocument {
  id: string;
  bid_id: string | null;
  doc_type: string | null;
  original_filename: string;
  content_type: string;
  size_bytes: number;
  status: DocumentStatus;
  quality: DocumentQuality;
  reviewed_facts: { page?: number; fields?: Record<string, string | boolean> };
  // {} until the AI has read the file; missing entirely on a backend before step 5
  extracted?: Extraction | Record<string, never>;
  created_at: string;
  // A document inside a merged PDF: the uploaded file and its pages there
  part_of: string | null;
  page_from: number | null;
  page_to: number | null;
}

export function hasExtraction(doc: ApiDocument): doc is ApiDocument & { extracted: Extraction } {
  return !!doc.extracted && "fields" in doc.extracted;
}

export type AiState = "done" | "checking" | "queued" | "reading" | "failed" | "notRead";

export function aiState(doc: ApiDocument): AiState {
  if (hasExtraction(doc)) return "done";
  const state = doc.quality.ai_status;
  if (state === "queued" || state === "reading" || state === "failed") return state;
  if (doc.status === "uploaded" || doc.status === "processing") return "checking";
  return "notRead";
}

export interface ApiJob {
  id: string;
  status: JobStatus;
  progress: number;
  error: string | null;
}

// ------------------------------------------------------------------ view types

export interface TenderView {
  id: string; // backend UUID, used in URLs
  reference: string; // e.g. PWDE-2026-001, shown to people
  title: string;
  status: ApiTenderStatus;
  estimatedCost: number;
  emd: number | null;
  bidEnd: string | null; // ISO date (yyyy-mm-dd), India time
  bidEndInput: string | null;
  completionMonths: number | null;
  region: Region | null; // PWD region, null = not set
  createdAt: string; // ISO date
  source: TenderSource;
  // Made by Create tender: which draft, which version, and whether that version is approved
  draft: { id: string; version: number | null; approved: boolean } | null;
}

export interface BidView {
  id: string;
  company: string;
  officialBidId: string | null;
  pan: string | null;
  gstin: string | null;
  status: string;
  submittedAt: string | null;
  quotedAmount: number | null; // known after the financial opening
}

/** "2026-12-15T11:30:00Z" -> "2026-12-15" as the date in India (UTC+5:30). */
export function indiaDate(iso: string): string {
  return new Date(new Date(iso).getTime() + 5.5 * 3600 * 1000).toISOString().slice(0, 10);
}

function toTender(t: ApiTender): TenderView {
  return {
    id: t.id,
    reference: t.reference_no,
    title: t.title,
    status: t.status,
    estimatedCost: Number(t.estimated_cost),
    emd: t.emd_amount === null ? null : Number(t.emd_amount),
    bidEnd: t.bid_submission_end ? indiaDate(t.bid_submission_end) : null,
    bidEndInput: t.bid_submission_end
      ? new Date(new Date(t.bid_submission_end).getTime() + 5.5 * 3600 * 1000).toISOString().slice(0, 16)
      : null,
    completionMonths: t.completion_months,
    region: isRegion(t.region) ? t.region : null,
    createdAt: indiaDate(t.created_at),
    source: t.source ?? "uploaded",
    draft: t.draft_id
      ? {
          id: t.draft_id,
          version: t.details?.from_draft?.version ?? null,
          approved: t.details?.from_draft?.approved ?? false,
        }
      : null,
  };
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
export const isUuid = (s: string) => UUID.test(s);

// ------------------------------------------------------------------ calls

export async function listTenders(): Promise<TenderView[]> {
  const rows = await apiFetch<ApiTender[]>("/tenders", { token: await getToken() });
  return rows.map(toTender);
}

/** One tender, or undefined if it doesn't exist or belongs to another department (404). */
export async function getTenderById(id: string): Promise<TenderView | undefined> {
  if (!isUuid(id)) return undefined;
  try {
    return toTender(await apiFetch<ApiTender>(`/tenders/${id}`, { token: await getToken() }));
  } catch (err) {
    if (err instanceof Error && "status" in err && err.status === 404) return undefined;
    throw err;
  }
}

export async function listBids(tenderId: string): Promise<BidView[]> {
  const rows = await apiFetch<ApiBid[]>(`/tenders/${tenderId}/bids`, { token: await getToken() });
  return rows.map((b) => ({
    id: b.id,
    company: b.company.name,
    officialBidId: b.official_bid_id,
    pan: b.company.pan,
    gstin: b.company.gstin,
    status: b.status,
    submittedAt: b.submitted_at ? indiaDate(b.submitted_at) : null,
    quotedAmount: b.quoted_amount === null ? null : Number(b.quoted_amount),
  }));
}

export type DocumentWithAi = ApiDocument & { ai: AiState };

export function documentIsPending(doc: DocumentWithAi): boolean {
  return doc.ai === "checking" || doc.ai === "queued" || doc.ai === "reading";
}

/** The AI is still looking for the documents inside this file. */
export function findingParts(doc: DocumentWithAi): boolean {
  return doc.quality.parts_status === "queued" || doc.quality.parts_status === "reading";
}

/** List tender files with their inspection and extraction state. */
export async function listDocuments(tenderId: string, bidId?: string): Promise<DocumentWithAi[]> {
  const query = bidId ? `?bid_id=${encodeURIComponent(bidId)}` : "";
  const docs = await apiFetch<ApiDocument[]>(`/tenders/${tenderId}/documents${query}`, { token: await getToken() });
  return docs.map((doc) => ({ ...doc, ai: aiState(doc) }));
}

/** One file of a tender or a bidder; undefined if it does not exist or is not ours to see. */
export async function getDocument(id: string): Promise<ApiDocument | undefined> {
  if (!isUuid(id)) return undefined;
  try {
    return await apiFetch<ApiDocument>(`/documents/${id}`, { token: await getToken() });
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return undefined;
    throw err;
  }
}
