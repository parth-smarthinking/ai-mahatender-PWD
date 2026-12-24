import { notFound } from "next/navigation";
import { lang } from "next/root-params";

import { isLocale, type Locale } from "./config";

// Each language's text is loaded only on the server, so it never adds to the
// JavaScript the browser downloads.
const dictionaries = {
  en: () => import("./dictionaries/en.json").then((m) => m.default),
  mr: () => import("./dictionaries/mr.json").then((m) => m.default),
};

export type Dictionary = Awaited<ReturnType<(typeof dictionaries)["en"]>>;

/** The current language, read from the URL (/en/... or /mr/...). Server components only. */
export async function getLocale(): Promise<Locale> {
  const value = await lang();
  if (!value || !isLocale(value)) notFound();
  return value;
}

/** All text for the current language. Server components only. */
export async function getDictionary(): Promise<Dictionary> {
  return dictionaries[await getLocale()]();
}
