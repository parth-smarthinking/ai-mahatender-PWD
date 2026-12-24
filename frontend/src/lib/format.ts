import type { Localized } from "@/dummy-data/types";
import { intlLocale, type Locale } from "@/i18n/config";

/** Pick the right language from a { en, mr } value. */
export function tr(text: Localized, locale: Locale): string {
  return text[locale];
}

/** "4.2% below" / "2% above" the estimate, as a signed percentage. */
export function pctVsEstimate(quoted: number, estimate: number): number {
  return Math.round(((quoted - estimate) / estimate) * 1000) / 10;
}

/** Fill {placeholders} in a translated sentence: fill("Hi {name}", { name: "Asha" }). */
export function fill(template: string, values: Record<string, string | number>): string {
  return template.replace(/\{(\w+)\}/g, (_, key: string) => String(values[key] ?? `{${key}}`));
}

// Numbers always use "en-IN": Indian grouping (1,34,54,500) with digits 0-9, which is
// how amounts are written in Maharashtra government documents in BOTH languages.
// ("mr-IN" with Latin digits falls back to Western grouping: 13,454,500.)
const NUMBER_LOCALE = "en-IN";

/** Full rupee amount in Indian grouping: 13454500 -> "₹1,34,54,500". */
export function formatINR(amount: number): string {
  return new Intl.NumberFormat(NUMBER_LOCALE, {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(amount);
}

/** Short amount in lakh or crore, as officers say it: 13454500 -> "₹1.35 Cr". */
export function formatShortINR(amount: number, locale: Locale): string {
  const units =
    locale === "mr" ? { crore: "कोटी", lakh: "लाख" } : { crore: "Cr", lakh: "lakh" };
  const number = new Intl.NumberFormat(NUMBER_LOCALE, { maximumFractionDigits: 2 });
  if (amount >= 1_00_00_000) return `₹${number.format(amount / 1_00_00_000)} ${units.crore}`;
  if (amount >= 1_00_000) return `₹${number.format(amount / 1_00_000)} ${units.lakh}`;
  return formatINR(amount);
}

/** "15 Dec 2026" in English, Marathi month names in Marathi (digits stay 0-9). */
export function formatDate(isoDate: string, locale: Locale): string {
  return new Intl.DateTimeFormat(intlLocale[locale], {
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(new Date(`${isoDate}T00:00:00+05:30`));
}

/**
 * "11 Dec 2026, 1:00 pm", always in India time. Takes the backend's UTC timestamps
 * ("2026-11-28T04:53:23Z") and the draft form's local values ("2026-12-11T13:00", already
 * India time, no zone), which we read as +05:30.
 */
export function formatDateTime(iso: string, locale: Locale): string {
  const hasZone = /(Z|[+-]\d{2}:?\d{2})$/.test(iso);
  return new Intl.DateTimeFormat(intlLocale[locale], {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZone: "Asia/Kolkata",
  }).format(new Date(hasZone ? iso : `${iso}+05:30`));
}
