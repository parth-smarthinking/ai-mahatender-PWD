"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { locales, type Locale } from "@/i18n/config";
import { cn } from "@/lib/utils";

const names: Record<Locale, string> = { en: "English", mr: "मराठी" };
// In the closed side panel the pill stands upright with short names.
const shortNames: Record<Locale, string> = { en: "EN", mr: "मरा" };
const pill =
  "inline-flex rounded-full bg-foreground/5 p-[3px] shadow-[inset_0_1px_2px_rgb(15_23_42/8%)] group-data-[collapsed=true]/sb:flex-col";

function Name({ locale }: { locale: Locale }) {
  return (
    <>
      <span className="group-data-[collapsed=true]/sb:hidden">{names[locale]}</span>
      <span className="hidden group-data-[collapsed=true]/sb:inline" aria-hidden>
        {shortNames[locale]}
      </span>
      <span className="sr-only hidden group-data-[collapsed=true]/sb:inline">{names[locale]}</span>
    </>
  );
}

/**
 * Two buttons in one pill instead of a dropdown: both languages are visible, each written
 * in its own script, so a user can find theirs without reading the other one.
 */
/** Placeholder with the same look, shown until the current URL is known (see NavLinksStatic). */
export function LanguageSwitcherStatic({ current, label }: { current: Locale; label: string }) {
  return (
    <div role="group" aria-label={label} className={pill}>
      {locales.map((locale) => (
        <span
          key={locale}
          lang={locale}
          className={cn(
            "rounded-full px-3 py-1 text-center text-sm font-semibold group-data-[collapsed=true]/sb:px-2 group-data-[collapsed=true]/sb:text-xs",
            locale === current ? "bg-card text-foreground shadow-[0_2px_6px_-2px_rgb(15_23_42/25%)]" : "text-muted-foreground",
          )}
        >
          <Name locale={locale} />
        </span>
      ))}
    </div>
  );
}

export function LanguageSwitcher({ current, label }: { current: Locale; label: string }) {
  const pathname = usePathname();
  const rest = pathname.replace(/^\/(en|mr)(?=\/|$)/, "");

  return (
    <div role="group" aria-label={label} className={pill}>
      {locales.map((locale) => (
        <Link
          key={locale}
          href={`/${locale}${rest}`}
          lang={locale}
          aria-current={locale === current ? "true" : undefined}
          className={cn(
            "rounded-full px-3 py-1 text-center text-sm font-semibold transition-colors duration-150 group-data-[collapsed=true]/sb:px-2 group-data-[collapsed=true]/sb:text-xs",
            locale === current
              ? "bg-card text-foreground shadow-[0_2px_6px_-2px_rgb(15_23_42/25%)]"
              : "text-muted-foreground hover:text-foreground",
          )}
        >
          <Name locale={locale} />
        </Link>
      ))}
    </div>
  );
}
