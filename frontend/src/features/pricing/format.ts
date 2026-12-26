import type { Dictionary } from "@/i18n/dictionaries";
import { fill, formatDay, formatTime } from "@/lib/format";

/** A rupee amount as it is in the BOQ: with paise only if there are any. */
export function exactINR(value: string): string {
  const amount = Number(value);
  const digits = Number.isInteger(amount) ? 0 : 2;
  return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", minimumFractionDigits: digits, maximumFractionDigits: digits }).format(amount);
}

/** A rate or a quantity: "3,390", "12.5". */
export function plain(value: string): string {
  return new Intl.NumberFormat("en-IN", { maximumFractionDigits: 3 }).format(Number(value));
}

/** "12.1% below" the estimate; `long` for a sentence of its own: "12.1% below estimate". */
export function versus(percent: string | null, dict: Dictionary, long = false): string {
  if (percent === null) return "–";
  const words = long ? dict.results : dict.common;
  return fill(Number(percent) <= 0 ? words.below : words.above, { pct: Math.abs(Number(percent)).toFixed(1) });
}

/** "22-12-2026, 11:40" in India. */
export function moment(iso: string): string {
  return `${formatDay(iso)}, ${formatTime(iso)}`;
}
