import "server-only";

import { ApiError, apiFetch } from "./api";
import { getToken } from "./auth";
import type { ApiTenderStatus, ExtractedValue } from "./tenders-api";

/*
  Tender criteria (backend step 6) and the evaluation assistant (step 7).
  Plain rule code on the backend: reading these costs no AI tokens.
*/

// ------------------------------------------------------------------ criteria (step 6)

export type CriterionMethod = "rule" | "llm" | "llm+rule" | "manual";

export interface ClauseReference {
  document_id: string;
  page: number;
  reference: string;
}

export interface Checklist {
  id: string;
  version: number;
  sources_current: boolean;
}

export interface Criterion {
  id: string;
  code: string; // "C1"
  title: string;
  check: string | null; // which backend rule judges it; null = officer judges by hand
  method: CriterionMethod;
  params: Record<string, unknown>; // e.g. { percent_of_estimated_cost: 50 }
  evidence_doc_types: string[];
  rule_text: string | null;
  source: string; // "template" | "manual" | "nit_ai" (read from the NIT by AI)
  needs_verification: boolean; // value not confirmed: from the template, or the AI wasn't sure
  nit_evidence: NitEvidence | null; // where in the NIT the AI found it
  clause: ClauseReference | null;
  mandatory: boolean;
  sort_order: number;
  thresholds: Record<string, unknown>; // calculated for this tender, money as decimal strings
  warnings: string[];
}

export interface NitEvidence {
  document_id: string;
  page: number | null;
  quote: string | null;
  confidence: number | null;
  from_nit: string[]; // parameter names whose value came from the NIT
  from_template: string[]; // parameter names that kept the template value
  quote_checked?: boolean; // false: read from a picture, so compare it yourself
  // Found by the backend's code, for the officer to see beside the values:
  exemption?: PaperPlace & { value: string };
  yearly?: PaperPlace & { days: number }; // the turnover is a share of the work's yearly value
}

/** Where something is printed in the tender papers. */
export interface PaperPlace {
  document_id: string;
  filename: string;
  page: number;
  quote: string;
}

export interface PaperAmount extends PaperPlace {
  value: number;
  pages: number[]; // every page that prints this amount
}

/** What the "read criteria from the NIT" job found (GET /jobs/{id} result). */
export interface NitReadResult {
  criteria: string[];
  needs_verification: string[];
  not_in_nit: string[]; // "C8 Electrical Supervisor ..." the NIT doesn't ask for
  mismatches: string[]; // NIT vs tender record, e.g. a different estimated cost: NOT changed
  issues: string[];
}

export interface Job<R = Record<string, unknown>> {
  id: string;
  kind: string;
  status: "queued" | "running" | "succeeded" | "failed";
  progress: number;
  result: R | null;
  error: string | null;
}

/** A background job, or undefined if it doesn't exist (or isn't ours to see). */
export async function getJob<R>(id: string): Promise<Job<R> | undefined> {
  try {
    return await apiFetch<Job<R>>(`/jobs/${id}`, { token: await getToken() });
  } catch (err) {
    if (err instanceof ApiError && [403, 404, 422].includes(err.status)) return undefined;
    throw err;
  }
}

export interface CriteriaTemplate {
  work_category: string;
  version: string;
  criteria: string[]; // "C1 Valid Electrical Contractor Licence"
}

export async function listCriteria(tenderId: string): Promise<Criterion[]> {
  return apiFetch<Criterion[]>(`/tenders/${tenderId}/criteria`, { token: await getToken() });
}

export async function getChecklist(tenderId: string): Promise<Checklist | null> {
  return apiFetch<Checklist | null>(`/tenders/${tenderId}/criteria/checklist`, { token: await getToken() });
}

/** Where the AI found something in the tender papers. */
export interface RequirementPlace {
  document_id: string;
  filename: string;
  page: number;
  quote?: string; // its words on that page
}

/** One requirement the AI found. The clear ones are ticked by the system. */
export interface RequirementSuggestion extends RequirementPlace {
  key: string;
  kind: string; // a backend check, or "other"
  title: string;
  params: Record<string, string | number>;
  document_type: string | null;
  conditional: boolean;
  listed: boolean; // in the tender's own list, not only in general conditions
  quote: string;
  quote_checked: boolean; // the backend found these exact words on that page
  also: RequirementPlace[];
  added: boolean;
  unclear: boolean; // the tender gives two values, or another one than was entered
}

export interface TenderReading {
  ai_on: boolean;
  has_files: boolean;
  job_id: string | null;
  status: "queued" | "running" | "succeeded" | "failed" | null;
  running: boolean;
  progress: number;
  current: boolean; // false: the tender files changed since
  ticked: boolean; // the system put the clear ones on the checklist already
  suggestions: RequirementSuggestion[];
  set_aside: (RequirementPlace & { title: string; reason: string })[];
  conflicts: string[];
  not_required: (RequirementPlace & { quote: string })[]; // "… is not necessary"
  unread: string[];
  documents: { filename: string; pages: number }[];
  boq: { document_id: string; filename: string; work: string; total: number | null }[];
  papers: {
    tender_fee?: PaperAmount[]; // every amount the tender prints
    earnest_money?: PaperAmount[];
    works?: (PaperPlace & { params: Record<string, number> }) | null; // 80 / 50 / 40 %
    yearly?: (PaperPlace & { days: number }) | null; // a turnover limit on the yearly value
    closing?: (PaperPlace & { value: string }) | null; // "2026-12-04T17:30", Indian time
    days?: number | null; // completion period in days, if the tender gives it so
    months?: number | null;
    yearly_value?: number | null; // estimated cost / days x 365
  };
}

export async function getRequirements(tenderId: string): Promise<TenderReading> {
  return apiFetch<TenderReading>(`/tenders/${tenderId}/requirements`, { token: await getToken() });
}

export async function listTemplates(): Promise<CriteriaTemplate[]> {
  return apiFetch<CriteriaTemplate[]>("/criteria-templates", { token: await getToken() });
}

/**
 * What kind of value each known parameter takes (mirrors the backend's check catalogue,
 * which also validates them: the backend has the final word and returns 422 if wrong).
 */
export type ParamKind = "percent" | "positive" | "years" | "text" | "class" | "money" | "yes_no" | "base";
export const PARAM_KINDS: Record<string, ParamKind> = {
  required_class: "class",
  percent_of_estimated_cost: "percent",
  percent_of: "base", // "estimated_cost" or "yearly_value"
  turnover_years: "years",
  similar_work_definition: "text",
  one_work_percent: "percent",
  two_works_percent: "percent",
  three_works_percent: "percent",
  similar_work_lookback_years: "years",
  M: "positive",
  required_amount: "money",
  exemption_allowed: "yes_no",
};

/** Document types a criterion can be checked from (domain/document_types.yaml). */
export const EVIDENCE_DOC_TYPES = [
  "electrical_contractor_licence",
  "pwd_registration_certificate",
  "supervisor_competency_certificate",
  "gst_registration_certificate",
  "pan_details",
  "turnover_ca_certificate",
  "work_completion_certificate",
  "bid_capacity_statement",
  "boq_quoted",
] as const;

/** An uploaded PDF that holds many documents; its documents are listed under it. */
export const MERGED_FILE = "merged_file";

export const TECHNICAL_DOC_TYPES = [
  ...EVIDENCE_DOC_TYPES.filter((type) => type !== "boq_quoted"),
  "tender_fee_receipt", "emd_receipt", "emd_exemption", "pan_aadhaar_link",
  "firm_constitution", "works_in_hand", "technical_personnel", "contractor_declaration",
  "tender_declaration", "self_attestation", "non_blacklisting", "document_affidavit",
  "site_visit_report", "technical_other",
] as const;

/** Tenders in these states still accept criteria changes; later the rules are locked. */
export const CRITERIA_EDITABLE: ApiTenderStatus[] = ["draft", "published", "bid_closed"];

// ------------------------------------------------------------------ evaluation (step 7)

export type ResultStatus = "MET" | "NOT_MET" | "UNCLEAR" | "NOT_APPLICABLE";
export type Overall = "QUALIFIED" | "DISQUALIFIED" | "CLARIFICATION_NEEDED" | "NOT_EVALUATED";
export type ApiBidStatus =
  | "submitted"
  | "under_evaluation"
  | "qualified"
  | "disqualified"
  | "clarification_requested"
  | "shortfall"
  | "withdrawn";

export interface Evidence {
  document_id: string;
  filename: string;
  field: string;
  value?: ExtractedValue | boolean; // what was checked (only when one bidder's result is opened)
  page: number | null;
  quote: string | null;
  confidence: number | null;
}

/** Something the AI couldn't read or judge, which the officer can answer. */
export interface Question {
  document_id: string;
  filename: string;
  field: string;
  // What the AI read there, if anything: not sure enough to use without the officer
  value?: ExtractedValue | boolean;
  page?: number | null;
  quote?: string | null;
}

export function questionsOf(result: CriterionResult): Question[] {
  return Array.isArray(result.details.questions) ? (result.details.questions as Question[]) : [];
}

/** The AI's comparison of one bidder's files with the whole checklist. */
export interface AICheck {
  status: "none" | "queued" | "reading" | "done" | "failed" | "skipped";
  running: boolean;
  progress: number;
  pages: number;
  to_read: number; // pages that would be sent to the AI if it is started now
  unread: { filename: string; pages: number[] }[];
  information: Record<string, { answer: string; reason: string; words: string; pages: { document_id: string; filename: string; page: number }[] }>;
}

export interface CriterionResult {
  criterion_id: string;
  area: "legal" | "work" | "finance" | "resources";
  mandatory: boolean;
  code: string;
  title: string;
  check: string | null; // the standard check, if it is one
  clause: ClauseReference | null;
  clause_quote: string | null; // the tender's own words on that page
  final_status: ResultStatus; // the officer's answer if given, else the system's
  system_status: ResultStatus;
  system_reason: string; // plain English, e.g. "Average Rs. 58,00,000 is below ..."
  details: Record<string, unknown> & {
    conditions?: { key: string; ok: boolean | null; found?: string; needed?: string }[];
  }; // the numbers the rule used
  evidence: Evidence[];
  officer_status: ResultStatus | null;
  officer_note: string | null;
  decided_by_id: string | null;
  decided_at: string | null;
  system_changed_since_decision: boolean; // a rerun changed the system answer after the decision
  evaluated_at: string;
}

export interface BidEvaluation {
  bid_id: string;
  company: string;
  official_bid_id: string | null;
  checklist_version: number | null;
  verification_dirty: boolean;
  bidder_ai?: boolean; // the AI may read this bidder's files
  ai_check?: AICheck | null;
  bid_status: ApiBidStatus;
  suggested: Overall;
  failing: string[];
  unclear: string[];
  undecided: string[];
  results: CriterionResult[];
}

export interface TenderEvaluation {
  tender_id: string;
  tender_status: ApiTenderStatus;
  criteria: string[]; // codes in order: the matrix columns
  bids: BidEvaluation[];
}

/** Bids whose result can still change (the officer can decide and finalize). */
export const OPEN_BID: ApiBidStatus[] = ["submitted", "under_evaluation", "clarification_requested", "shortfall"];

export async function getTenderEvaluation(tenderId: string): Promise<TenderEvaluation> {
  return apiFetch<TenderEvaluation>(`/tenders/${tenderId}/evaluation`, { token: await getToken() });
}

export type StepState = "waiting" | "running" | "done" | "failed";

/** How far the background work on one bidder is (backend app/schemas/progress.py). */
export interface BidProgress {
  running: boolean;
  files: {
    id: string;
    filename: string;
    pages: number | null;
    opened: StepState;
    finding: StepState | null; // null: not needed, the type of the file is known
    pages_read: number;
    found: { doc_type: string; page: number }[]; // the kinds of document seen so far
    documents: { id: string; doc_type: string | null; page: number | null; state: StepState }[];
    percent: number; // of the work on this file, counted in pages
  }[];
  requirements: { id: string; title: string; state: StepState }[]; // while the AI compares them
}

export async function getBidProgress(tenderId: string, bidId: string): Promise<BidProgress> {
  return apiFetch<BidProgress>(`/tenders/${tenderId}/bids/${bidId}/progress`, { token: await getToken() });
}

/** One bid's evaluation, or undefined if the bid doesn't exist on this tender. */
export async function getBidEvaluation(tenderId: string, bidId: string): Promise<BidEvaluation | undefined> {
  try {
    return await apiFetch<BidEvaluation>(`/tenders/${tenderId}/bids/${bidId}/evaluation`, { token: await getToken() });
  } catch (err) {
    if (err instanceof ApiError && (err.status === 404 || err.status === 422)) return undefined;
    throw err;
  }
}
