import type { Tone } from "@/components/status-badge";
import { asItems, itemsTotal } from "@/lib/draft-items";
import { fill, formatINR } from "@/lib/format";
import type { Draft, DraftTemplate } from "@/lib/drafts-api";

import type { StackLine } from "./document-stack";
import type { FormField } from "./draft-field";

export const draftTone: Record<Draft["status"], Tone> = { editing: "info", generated: "warning", approved: "success" };

/** A text value of the draft ("" when empty, or for the items table). */
export function textOf(draft: Draft, name: string): string {
  const v = draft.fields[name]?.value;
  return typeof v === "string" ? v : "";
}

/** A draft's name in lists and headers: the name of work once it is known. */
export function draftName(draft: Draft, untitled: string): string {
  return textOf(draft, "name_of_work") || untitled;
}

/**
 * The draft's values as form fields, in the order of `names`. `showError` decides which of the
 * backend's errors to show: the form in steps hides "Missing" on a step the officer hasn't
 * tried to leave yet, so a fresh step doesn't open full of red.
 */
export function toFormFields(
  template: DraftTemplate | undefined,
  draft: Draft,
  names?: string[],
  showError: (name: string, value: string) => boolean = () => true,
): FormField[] {
  const all = template?.fields ?? [];
  const list = names ? names.map((n) => all.find((f) => f.name === n)).filter((f) => f !== undefined) : all;
  return list.map((f) => {
    const v = draft.fields[f.name];
    const value = typeof v?.value === "string" ? v.value : "";
    const rows = f.type === "items" ? asItems(v?.value) : undefined;
    const error = draft.errors[f.name];
    return {
      name: f.name,
      label: f.label,
      type: f.type,
      required: f.required,
      example: f.example,
      help: f.help,
      maxLength: f.max_length,
      value,
      source: v?.source ?? null,
      quote: v?.quote ?? null,
      confidence: v?.confidence ?? null,
      rows,
      columns: f.columns ?? undefined,
      suggestion: f.name === "estimated_cost" ? costFromItems(draft, value) : undefined,
      error: error && showError(f.name, rows ? (rows.length ? "rows" : "") : value) ? error : null,
      warnings: draft.warnings.filter((w) => w.field === f.name).map((w) => w.message),
    };
  });
}

/** Which step (1-based) holds a field, for "fix it in step 2" links. */
export function stepOf(template: DraftTemplate | undefined, field: string): number {
  const i = (template?.steps ?? []).findIndex((s) => s.fields.includes(field));
  return i < 0 ? 1 : i + 1;
}

/**
 * When the template has a Schedule B (items), the amount put to tender must equal its total
 * rounded to the rupee. Offer that figure for the cost box ("Use the total") when it differs.
 */
function costFromItems(draft: Draft, current: string): string | undefined {
  const rows = asItems(draft.fields.items?.value);
  if (rows.length === 0) return undefined;
  const { rounded } = itemsTotal(rows);
  return rounded > 0 && String(rounded) !== current ? String(rounded) : undefined;
}

/**
 * What the 3D document stack shows for a draft: the three document names (bottom to top),
 * how far the steps are done, the key values "typed" on the top sheet, and the stamp.
 */
export function stackFor(
  draft: Draft,
  template: DraftTemplate | undefined,
  labels: { stampDraft: string; status: Record<Draft["status"], string>; summary: string },
) {
  const steps = template?.steps ?? [];
  const done = steps.filter((st) => st.fields.every((f) => !draft.errors[f])).length;
  const label = (name: string) => template?.fields.find((f) => f.name === name)?.label ?? name;
  const lines: StackLine[] = [];
  for (const name of ["notice_no", "estimate_no", "name_of_work"]) {
    const v = textOf(draft, name);
    if (v) lines.push({ label: label(name), value: v });
  }
  const cost = textOf(draft, "estimated_cost");
  if (/^\d+$/.test(cost)) lines.push({ label: label("estimated_cost"), value: formatINR(Number(cost)) });
  const docs = template?.documents;
  return {
    docs: [docs?.boq ?? "BOQ", docs?.notice ?? "Notice", docs?.dtp ?? "DTP"] as [string, string, string],
    progress: steps.length ? done / steps.length : 0,
    lines,
    state: draft.status,
    stamp: draft.status === "editing" ? labels.stampDraft : labels.status[draft.status],
    summary: fill(labels.summary, { done, total: steps.length, status: labels.status[draft.status] }),
  };
}
