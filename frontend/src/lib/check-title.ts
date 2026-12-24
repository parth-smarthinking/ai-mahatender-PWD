import type { Locale } from "@/i18n/config";

/**
 * A requirement's title on the screen. Titles are stored in English; the standard checks
 * (tender fee, turnover ...) have a Marathi name in the dictionary.
 */
export function checkTitle(item: { check: string | null; title: string }, names: Record<string, string>, locale: Locale): string {
  return (locale === "mr" && item.check && names[item.check]) || item.title;
}
