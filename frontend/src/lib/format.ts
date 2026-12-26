import type { Localized } from "@/dummy-data/types";
import { intlLocale, type Locale } from "@/i18n/config";

/** Pick the right language from a { en, mr } value. */
export function tr(text: Localized, locale: Locale): string {
  return text[locale];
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

/** The same without the sign, for a column headed "(₹)": 13454500 -> "1,34,54,500". */
export function formatAmount(amount: number): string {
  return new Intl.NumberFormat(NUMBER_LOCALE, { maximumFractionDigits: 0 }).format(amount);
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

/** "₹45.0 L", "₹1.3 Cr": one decimal, where a list has little room. */
export function formatLakh(amount: number, locale: Locale): string {
  const units = locale === "mr" ? { crore: "कोटी", lakh: "लाख" } : { crore: "Cr", lakh: "L" };
  const number = new Intl.NumberFormat(NUMBER_LOCALE, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  if (amount >= 1_00_00_000) return `₹${number.format(amount / 1_00_00_000)} ${units.crore}`;
  if (amount >= 1_00_000) return `₹${number.format(amount / 1_00_000)} ${units.lakh}`;
  return formatINR(amount);
}

const INDIA = "Asia/Kolkata";

/** The parts of a moment in India: a day ("2026-12-28") or the backend's UTC timestamp. */
function partsOf(iso: string, locale: Locale, month: "2-digit" | "short" | "long") {
  const at = new Date(iso.length === 10 ? `${iso}T00:00:00+05:30` : iso);
  const options = { day: "2-digit", month, year: "numeric", weekday: "long", hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: INDIA } as const;
  const parts = new Intl.DateTimeFormat(intlLocale[locale], options).formatToParts(at);
  return Object.fromEntries(parts.map((p) => [p.type, p.value]));
}

/** "28-12-2026", as on government papers. */
export function formatDay(iso: string): string {
  const p = partsOf(iso, "en", "2-digit");
  return `${p.day}-${p.month}-${p.year}`;
}

/** "28 Dec 2026", the day always with two digits. */
export function formatShortDay(iso: string, locale: Locale): string {
  const p = partsOf(iso, locale, "short");
  return `${p.day} ${p.month} ${p.year}`;
}

/** "Saturday, 26 December 2026". */
export function formatLongDay(iso: string, locale: Locale): string {
  const p = partsOf(iso, locale, "long");
  return `${p.weekday}, ${p.day} ${p.month} ${p.year}`;
}

/** "16:20", in India. */
export function formatTime(iso: string): string {
  const p = partsOf(iso, "en", "2-digit");
  return `${p.hour}:${p.minute}`;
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
