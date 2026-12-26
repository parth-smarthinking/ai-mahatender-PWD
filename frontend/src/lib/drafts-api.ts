import "server-only";

import { ApiError, apiFetch } from "./api";
import { getToken } from "./auth";
import type { ItemColumn, ItemRow } from "./draft-items";

/*
  "Create tender with AI" (feature D), officer side. The officer types or speaks the tender
  details, the AI fills the template's form, the officer corrects it, and the backend makes
  the three documents (DTP, notice, BOQ) from the division's approved template.
  Endpoints: /api/v1/tender-drafts/... (tender_officer and admin only).
*/

export type FieldType = "text" | "amount" | "datetime" | "items"; // items: a table of rows (Schedule B)
export type DocKey = "dtp" | "notice" | "boq";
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

/** Where a value came from: read by the AI, typed by the officer, or the division's standard text. */
export type FieldSource = "ai" | "officer" | "template";

export interface FieldValue {
  value: string | ItemRow[] | null; // a list of rows for an "items" field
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
}

export interface Inserted {
  field: string;
  label: string;
  text: string;
  page?: number; // DTP and notice
  cell?: [number, number]; // BOQ: [row, column], counted from 0
}

export interface VersionCheck {
  document: DocKey | "all";
  check: string; // values_present, old_tender_removed, boq_format_intact, ..._consistent
  ok: boolean;
  detail: string | null;
}

export interface Version extends VersionSummary {
  values: Record<string, string | ItemRow[]>;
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
async function orUndefined<T>(call: Promise<T>): Promise<T | undefined> {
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
