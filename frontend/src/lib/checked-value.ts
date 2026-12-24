import type { Locale } from "@/i18n/config";
import { formatDate, formatDateTime, formatINR } from "@/lib/format";
import type { ExtractedValue } from "@/lib/tenders-api";

export type CheckedValue = ExtractedValue | boolean | undefined;

/** A value that a rule checked, as one line of text: "28 Nov 2029", "2024-25: ₹1,45,54,22,187". */
export function checkedText(field: string, value: CheckedValue, locale: Locale, answers: { yes: string; no: string }): string | null {
  const one = (name: string, v: string | number | boolean | null): string => {
    if (v === null) return "–";
    if (typeof v === "boolean") return v ? answers.yes : answers.no;
    const amount = name.endsWith("_inr") || field === "turnover_by_fy";
    if (amount && v !== "" && Number.isFinite(Number(v))) return formatINR(Number(v));
    if (typeof v === "number") return String(v);
    if (/^\d{4}-\d{2}-\d{2}$/.test(v)) return formatDate(v, locale);
    if (/^\d{4}-\d{2}-\d{2}T/.test(v)) return formatDateTime(v, locale);
    return v;
  };
  if (value === undefined || value === null || value === "") return null;
  if (typeof value !== "object") return one(field, value);
  const rows = Array.isArray(value) ? value : [value];
  const parts = rows.flatMap((row) =>
    Object.entries(row).map(([k, v]) => (Array.isArray(value) ? one(k, v) : `${k}: ${one(k, v)}`)));
  return parts.join("; ") || null;
}

/** The same value as it is looked for on the page (the server knows how dates and amounts are written). */
export function wordsOf(value: CheckedValue): string[] {
  if (value === undefined || value === null || typeof value === "boolean") return [];
  if (typeof value !== "object") return [String(value)].filter((v) => v.trim() !== "");
  const rows = Array.isArray(value) ? value : [value];
  const found = rows.flatMap((row) => Object.values(row)).filter((v) => v !== null && v !== "" && v !== 0).map(String);
  return [...new Set(found)].slice(0, 10);
}
