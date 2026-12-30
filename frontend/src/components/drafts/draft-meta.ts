import { allItems, asItems, asSubItems, itemsTotal } from "@/lib/draft-items";
import type { Draft, DraftTemplate, RequirementRow } from "@/lib/drafts-api";
import { fill, formatDay, formatINR, formatTime } from "@/lib/format";

import type { SheetTexts } from "./document-stack";
import type { FormField } from "./draft-field";
import type { WorkName } from "./setup-names";

/** A text value of the draft ("" when empty, or for the items table). */
export function textOf(draft: Draft, name: string): string {
  const v = draft.fields[name]?.value;
  return typeof v === "string" ? v : "";
}

/** A draft's name in lists and headers: the name of work once it is known. */
export function draftName(draft: Draft, untitled: string): string {
  return textOf(draft, "name_of_work") || untitled;
}

/** "South Mumbai Electrical Division - B-1 percentage rate tender" -> "… - B-1", where there is little room. */
export const shortTitle = (title: string) => title.replace(/^(.* - B-1)\s.*$/, "$1");

/** "25-12-2026 11:20" in India. The form's own dates ("2026-12-11T13:00") are India time already. */
export function when(iso: string): string {
  const at = /(Z|[+-]\d{2}:?\d{2})$/.test(iso) ? iso : `${iso}+05:30`;
  return `${formatDay(at)} ${formatTime(at)}`;
}

/** "Saved 2 min ago"; after an hour the day and the time. */
export function savedText(iso: string, now: number, d: { savedNow: string; savedMinutes: string; savedAt: string }): string {
  const minutes = Math.floor((now - Date.parse(iso)) / 60_000);
  if (minutes < 1) return d.savedNow;
  return minutes < 60 ? fill(d.savedMinutes, { n: minutes }) : fill(d.savedAt, { when: when(iso) });
}

/**
 * The draft's values as form fields, in the order of `names`. `showError` decides which of the
 * backend's errors to show: the form in steps hides "Missing" on a step the officer hasn't
 * tried to leave yet, so a fresh step doesn't open full of red. `works` are the kinds of work of
 * a draft with a setup: its items are a table for each.
 */
export function toFormFields(
  template: DraftTemplate | undefined,
  draft: Draft,
  names?: string[],
  showError: (name: string, value: string) => boolean = () => true,
  works?: WorkName[],
): FormField[] {
  const all = template?.fields ?? [];
  const list = names ? names.map((n) => all.find((f) => f.name === n)).filter((f) => f !== undefined) : all;
  return list.map((f) => {
    const v = draft.fields[f.name];
    const value = typeof v?.value === "string" ? v.value : "";
    const items = f.type === "items";
    const rows = items && !works ? asItems(v?.value) : undefined;
    const subWorks = items && works ? works.map((w) => ({ ...w, rows: asItems(asSubItems(v?.value)[w.key]) })) : undefined;
    const requirements = f.type === "requirements" ? (draft.requirements ?? (Array.isArray(v?.value) ? (v.value as RequirementRow[]) : [])) : undefined;
    const filled = rows ?? subWorks?.flatMap((w) => w.rows) ?? requirements;
    const error = draft.errors[f.name];
    return {
      name: f.name,
      label: f.label,
      type: f.type,
      required: f.required,
      example: f.example,
      help: f.help,
      maxLength: f.max_length,
      options: f.options ?? undefined,
      meeting: f.widget === "meeting",
      value,
      source: v?.source ?? null,
      quote: v?.quote ?? null,
      confidence: v?.confidence ?? null,
      rows,
      subWorks,
      requirements,
      columns: f.columns ?? undefined,
      suggestion: f.name === "estimated_cost" ? costFromItems(draft) : undefined,
      error: error && showError(f.name, filled ? (filled.length ? "rows" : "") : value) ? error : null,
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
 * rounded to the rupee. The cost box offers that figure ("Use Schedule B total").
 */
function costFromItems(draft: Draft): string | undefined {
  const { rounded } = itemsTotal(allItems(draft.fields.items?.value));
  return rounded > 0 ? String(rounded) : undefined;
}

/** What the picture of the three papers shows for a draft, and how many steps are filled. */
export function stackFor(
  draft: Draft,
  template: DraftTemplate | undefined,
  labels: { stampDraft: string; notice: string; estimate: string; status: Record<Draft["status"], string>; summary: string },
) {
  const steps = template?.steps ?? [];
  const done = steps.filter((st) => st.fields.every((f) => !draft.errors[f])).length;
  const [notice, year, estimate, cost] = ["notice_no", "financial_year", "estimate_no", "estimated_cost"].map((n) => textOf(draft, n));
  const docs = template?.documents;
  const plain = (title: string) => title.replace(/\s*\(.*\)$/, "");
  const boqVersion = /\d+\.\d+/.exec(docs?.boq ?? "")?.[0];
  const sheets: SheetTexts = {
    boq: boqVersion ? `BOQ · v${boqVersion}` : "BOQ",
    notice: plain(docs?.notice ?? "Notice"),
    dtp: plain(docs?.dtp ?? "DTP"),
    lines: [
      notice && fill(labels.notice, { n: [notice, year].filter(Boolean).join("/") }),
      estimate && fill(labels.estimate, { n: estimate }),
    ].filter(Boolean),
    work: textOf(draft, "name_of_work"),
    cost: /^\d+$/.test(cost) ? formatINR(Number(cost)) : "",
  };
  return {
    sheets,
    done,
    total: steps.length,
    documents: docs ? [docs.dtp, docs.notice, docs.boq] : [],
    state: draft.status,
    stamp: draft.status === "editing" ? labels.stampDraft : labels.status[draft.status],
    summary: fill(labels.summary, { done, total: steps.length, status: labels.status[draft.status] }),
  };
}
