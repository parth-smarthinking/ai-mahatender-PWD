// Shapes of the data the frontend works with. The backend will return the same shapes.

/** Text a user reads, in both languages. */
export interface Localized {
  en: string;
  mr: string;
}

export type TenderStatus = "draft" | "open" | "evaluation" | "awarded";

export type WorkType =
  | "building_electrification"
  | "street_lighting"
  | "substation"
  | "dg_set"
  | "lift"
  | "maintenance";

export interface Tender {
  id: string;
  nameOfWork: string;
  workType: WorkType;
  division: string;
  district: string;
  estimatedCost: number;
  emd: number;
  completionMonths: number;
  bidStartDate: string; // ISO dates
  bidEndDate: string;
  technicalOpeningDate: string;
  status: TenderStatus;
  bidsReceived: number;
  awardedTo?: { bidder: string; amount: number };
}

export type CriterionCode = "C1" | "C2" | "C3" | "C4" | "C5" | "C6" | "C7" | "C8";

export interface Criterion {
  code: CriterionCode;
  title: Localized;
  requirement: Localized;
  /** rule = checked by code; ai = needs judgement (e.g. "is this similar work?") */
  method: "rule" | "ai";
}

export type DocType =
  | "electrical_contractor_licence"
  | "pwd_registration_certificate"
  | "supervisor_competency_certificate"
  | "gst_registration_certificate"
  | "pan_details"
  | "turnover_ca_certificate"
  | "work_completion_certificate"
  | "bid_capacity_statement";

export interface ExtractedField {
  label: Localized;
  value: string;
}

export interface BidDocument {
  id: string;
  fileName: string;
  docType: DocType;
  pages: number;
  quality: "clear" | "scanned" | "blurry";
  fields: ExtractedField[];
}

export interface Evidence {
  documentId: string;
  page: number;
  quote: string;
}

export type CriterionStatus = "met" | "not_met" | "unclear";

export interface CriterionResult {
  code: CriterionCode;
  status: CriterionStatus;
  /** How sure the AI is, 0 to 1. Below 0.6 we always mark "unclear". */
  confidence: number;
  reason: Localized;
  evidence: Evidence[];
  calculation?: { label: Localized; value: string }[];
}

export type BidStatus = "qualified" | "disqualified" | "clarification";

export interface Bid {
  code: string;
  bidder: string;
  constitution: string;
  pan: string;
  gstin: string;
  city: string;
  status: BidStatus;
  documents: BidDocument[];
  results: CriterionResult[];
  quotedRates: number[]; // aligned with the tender's BOQ items
  quotedTotal: number;
}

export interface BoqItem {
  no: number;
  description: string;
  unit: string;
  quantity: number;
  estimatedRate: number;
}

export interface TimelineEvent {
  date: string;
  label: Localized;
  done: boolean;
}

export interface TenderDetail {
  tender: Tender;
  criteria: Criterion[];
  bids: Bid[];
  boq: BoqItem[];
  timeline: TimelineEvent[];
}
