import "server-only";

import { ApiError, apiFetch } from "./api";
import { getToken } from "./auth";
import type { ItemColumn, ItemRow, SubItems } from "./draft-items";

/*
  "Create tender with AI" (feature D), officer side. The officer types or speaks the tender
  details, the AI fills the template's form, the officer corrects it, and the backend makes
  the three documents (DTP, notice, BOQ) from the division's approved template.
  Endpoints: /api/v1/tender-drafts/... (tender_officer and admin only).

  Two kinds of drafts: an older one was started from a template (template_key) and has no
  `setup`; a new one has a setup (division, office, kinds of work), and its steps, calculated
  values and bidder documents come with the draft itself.
*/

// items: a table of rows (Schedule B); requirements: the documents and criteria asked of bidders
export type FieldType = "text" | "amount" | "datetime" | "items" | "requirements";
export type DocKey = "dtp" | "notice" | "boq";
export type DocFormat = "docx" | "pdf" | "xls";
export const DOC_KEYS: DocKey[] = ["dtp", "notice", "boq"];

export interface TemplateField {
  name: string;
  label: string;
  type: FieldType;
  required: boolean;
  default: string | null;
  example: string | null;
  help: string | null;
  max_length: number | null;
  pattern: string | null;
  options?: { value: string; label: string }[] | null; // the answers to pick from
  widget?: string | null; // "meeting": applicable or not, then its date, time and place
  columns?: ItemColumn[] | null; // only for type "items"
}

/** One page of the form in steps: a title, a hint, and its fields in order. */
export interface TemplateStep {
  key: string;
  title: string;
  help: string | null;
  fields: string[];
}

export interface DraftTemplate {
  key: string;
  title: string;
  division: string;
  version: number;
  documents: Record<DocKey, string>;
  fields: TemplateField[];
  steps: TemplateStep[]; // together they hold every field exactly once
}

/** What a new tender can be set up with: a division, its offices and its kinds of work. */
export interface SetupOptions {
  division: string;
  title: string;
  yours: boolean;
  formats: { key: string; title: string; sections: string[] }[]; // the sections a clause can stand in, in printing order
  offices: { key: string; name: string; format: string }[]; // the office decides the DTP format
  // sub_work false (a maintenance contract): it only says how another kind of work is done, and has no items
  work_types: { key: string; title: string; manpower: boolean; sub_work: boolean }[];
  template_key?: string; // a division without a setup yet: its tenders start from this older form
}

export interface DraftSetup {
  division: string;
  dtp_format: string;
  office: string;
  work_types: string[]; // in the order they were picked: the DTP prints them in this order
}

export const CALCULATED_NAMES = ["emd", "security_deposit", "sd_initial", "sd_from_bills", "tender_fee", "time_limit", "defect_liability", "defect_liability_after"] as const;
export type CalculatedName = (typeof CALCULATED_NAMES)[number];

/** A value the backend works out by a rule ("1% of estimated cost"), unless the officer changed it. */
export interface CalculatedValue {
  value: string | null;
  rule: string;
  overridden: boolean;
}

export interface SubWork {
  work_type: string;
  title: string;
  items_count: number;
  subtotal: string | null; // null while a row is not complete
}

/** One document or criterion asked of the bidders. */
export interface RequirementRow {
  code: string;
  title: string;
  check: string | null;
  documents: string[]; // document type keys, or the officer's own words
  params: Record<string, string | number>;
  limits?: Record<string, [number, number]>; // allowed min and max per param
  included?: boolean; // absent: the row being there means it is included
  custom: boolean;
}

export interface ClausePreview {
  section: string;
  title: string;
  labels: string[]; // kinds of work; none = all works
}

/** Where a value came from: read by the AI, typed by the officer, the division's standard text, or a money rule. */
export type FieldSource = "ai" | "officer" | "template" | "rule";

export interface FieldValue {
  value: string | ItemRow[] | SubItems | RequirementRow[] | null; // a list of rows for an "items" field
  source: FieldSource;
  quote?: string | null; // the officer's own words the AI took it from
  confidence?: number | null;
}

export interface DraftQuestion {
  field: string;
  kind: "missing" | "unclear" | "invalid" | "conflict";
  question: string;
}

/** The AI read a different value than the one the officer typed: it never overwrites theirs. */
export interface DraftConflict {
  field: string;
  yours: string;
  text_says: string;
  quote: string | null;
}

export interface VersionSummary {
  number: number;
  created_at: string;
  draft_revision: number;
  checks_ok: boolean;
  approved_at: string | null;
  current: boolean; // made from the values as they are now
}

export interface Draft {
  id: string;
  template_key: string;
  template_title: string;
  status: "editing" | "generated" | "approved";
  revision: number; // sent back with every edit, so two people can't overwrite each other
  input_text: string | null;
  fields: Record<string, FieldValue>;
  questions: DraftQuestion[];
  errors: Record<string, string>;
  warnings: { field: string; message: string }[];
  conflicts: DraftConflict[];
  ready_to_generate: boolean;
  versions: VersionSummary[];
  approved_version: number | null;
  created_at: string;
  updated_at: string;
  tender?: { id: string; reference_no: string } | null; // in the Tenders section (first Generate)
  tender_problem?: string | null; // why it is not in Tenders yet

  // Only a draft with a setup has these
  setup?: DraftSetup | null;
  steps?: TemplateStep[]; // of the DTP format and of each kind of work, merged
  form_fields?: TemplateField[]; // what the steps' names mean (label, type)
  calculated?: Partial<Record<CalculatedName, CalculatedValue>>;
  sub_works?: SubWork[];
  requirements?: RequirementRow[];
  clauses_preview?: ClausePreview[];
}

export interface Inserted {
  field: string;
  label: string;
  text: string;
  page?: number; // DTP and notice
  cell?: [number, number]; // BOQ: [row, column], counted from 0
}

export interface VersionCheck {
  document?: DocKey | "all" | null;
  check: string; // values_present, old_tender_removed, boq_format_intact, ..._consistent
  ok: boolean;
  detail: string | null;
  page?: number | null;
  line?: number | null;
  level?: "block" | "warning"; // a failed "warning" doesn't stop the officer
}

/** One paragraph of a Word file that is not as it was generated. */
export interface WordChange {
  document: "dtp" | "notice";
  before: string; // empty: added
  after: string; // empty: removed
  locked: boolean; // standard legal text
  values: string[]; // facts of the tender that are no longer there, e.g. ["emd"]
}
/** The Word files of a version, which the officer may change until it is approved. */
export interface WordFiles {
  documents: ("dtp" | "notice")[];
  editable: boolean;
  edited: boolean;
  saved_at: string | null;
  pdf_ready: boolean; // the PDFs are of the Word files as they are now
  changes: WordChange[];
}
export interface Version extends VersionSummary {
  word?: WordFiles | null; // missing: made without the editing step
  values: Record<string, FieldValue["value"]>;
  inserted: Record<DocKey, Inserted[]>;
  checks: VersionCheck[];
  previews: DocKey[]; // the BOQ has no preview file
  downloads: DocKey[]; // filled only after approval
}

export interface HistoryEntry {
  at: string;
  by: string | null; // email
  by_name?: string | null;
  action: string; // tender_draft.created | ai_read | fields_changed | generated | approved | downloaded | transcribed
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
}

const auth = async () => ({ token: await getToken() });

/** undefined when the id is not a draft of this department (404) or not a valid id (422). */
export async function orUndefined<T>(call: Promise<T>): Promise<T | undefined> {
  try {
    return await call;
  } catch (err) {
    if (err instanceof ApiError && (err.status === 404 || err.status === 422)) return undefined;
    throw err;
  }
}

export async function listDraftTemplates(): Promise<DraftTemplate[]> {
  return apiFetch<DraftTemplate[]>("/tender-drafts/templates", await auth());
}

/** undefined: this backend has no setups yet, so a draft starts from a template. */
export async function getSetupOptions(): Promise<SetupOptions[] | undefined> {
  // A backend without this address takes "setup-options" for a draft's id: 422, not 404
  return orUndefined(apiFetch<SetupOptions[]>("/tender-drafts/setup-options", await auth()));
}

/** Is the AI switched on? undefined: this backend does not say. */
export async function getDraftAi(): Promise<boolean | undefined> {
  const state = await orUndefined(apiFetch<{ ai_on: boolean }>("/tender-drafts/ai", await auth()));
  return state?.ai_on;
}

export async function listDrafts(): Promise<Draft[]> {
  return apiFetch<Draft[]>("/tender-drafts", await auth());
}

export async function getDraft(id: string): Promise<Draft | undefined> {
  return orUndefined(apiFetch<Draft>(`/tender-drafts/${id}`, await auth()));
}

export async function getDraftVersion(id: string, n: number): Promise<Version | undefined> {
  return orUndefined(apiFetch<Version>(`/tender-drafts/${id}/versions/${n}`, await auth()));
}

export async function getDraftHistory(id: string): Promise<HistoryEntry[]> {
  return apiFetch<HistoryEntry[]>(`/tender-drafts/${id}/history`, await auth());
}
