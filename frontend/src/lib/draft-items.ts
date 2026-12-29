/*
  Schedule B items of a tender draft (Dhule template): one row per item of the estimate.
  Shared by the browser (the editable table) and the server pages (review, history).
  The sums here are for DISPLAY only; the backend works out the real figures (and rates in
  words) and checks that the amount put to tender equals the total rounded to the rupee.
*/

export type ItemColumnType = "text" | "number" | "amount";

export interface ItemColumn {
  name: string; // description | quantity | unit | rate | spec_code | specification
  label: string;
  type: ItemColumnType;
  required: boolean;
  max_length?: number | null;
  example?: string | null;
}

/** One row as the backend stores it. Quantity and rate are sent as strings ("320", "100.80"). */
export interface ItemRow {
  description: string;
  quantity: string;
  unit: string;
  rate: string;
  spec_code?: string | null;
  specification?: string | null;
}

export const ITEM_KEYS = ["description", "quantity", "unit", "rate", "spec_code", "specification"] as const;

const num = (s: string | null | undefined) => {
  const n = Number(String(s ?? "").replace(/,/g, "").trim());
  return String(s ?? "").trim() !== "" && Number.isFinite(n) ? n : null;
};

/** quantity × rate, rounded to paise; null while either box is empty or not a number. */
export function itemAmount(row: Pick<ItemRow, "quantity" | "rate">): number | null {
  const q = num(row.quantity);
  const r = num(row.rate);
  if (q === null || r === null) return null;
  return Math.round(q * r * 100) / 100;
}

/** Sum of the row amounts (in paise, so 0.1 + 0.2 stays exact), and that sum rounded to the rupee. */
export function itemsTotal(rows: Pick<ItemRow, "quantity" | "rate">[]): { total: number; rounded: number } {
  const paise = rows.reduce((sum, r) => sum + Math.round((itemAmount(r) ?? 0) * 100), 0);
  return { total: paise / 100, rounded: Math.round(paise / 100) };
}

/** The stored value as rows (the backend sends a list; anything else counts as no rows). */
export function asItems(value: unknown): ItemRow[] {
  return Array.isArray(value) ? (value as ItemRow[]) : [];
}

/** Items per kind of work ("sub-works"), of a draft with a setup: { ei: [rows], cctv: [rows] }. */
export type SubItems = Record<string, ItemRow[]>;

export function asSubItems(value: unknown): SubItems {
  return value && typeof value === "object" && !Array.isArray(value) ? (value as SubItems) : {};
}

/** Every item of the draft, whether it has one table or one per kind of work. */
export function allItems(value: unknown): ItemRow[] {
  return Array.isArray(value) ? asItems(value) : Object.values(asSubItems(value)).flatMap(asItems);
}

/** ₹ with paise, in Indian grouping: 1396043.5 -> "₹13,96,043.50". */
export function formatPaise(amount: number): string {
  return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(amount);
}

/** "Item 2: rate must be ..." -> 2 (which row the backend's message is about), else null. */
export function rowOfError(message: string | null | undefined): number | null {
  const m = /\bItem (\d+)\b/i.exec(message ?? "");
  return m ? Number(m[1]) : null;
}
