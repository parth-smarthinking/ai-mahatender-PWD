// Languages the app supports. The first part of every URL is the language: /en/... or /mr/...
export const locales = ["en", "mr"] as const;
export type Locale = (typeof locales)[number];
export const defaultLocale: Locale = "en";

export function isLocale(value: string): value is Locale {
  return (locales as readonly string[]).includes(value);
}

// Intl locale used for numbers and dates. Marathi keeps Latin digits (1, 2, 3),
// which is what Maharashtra government documents use for amounts.
export const intlLocale: Record<Locale, string> = {
  en: "en-IN",
  mr: "mr-IN-u-nu-latn",
};
