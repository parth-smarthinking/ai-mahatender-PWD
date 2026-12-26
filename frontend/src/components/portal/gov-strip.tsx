import Link from "next/link";

import { PlainTextSize } from "@/components/text-size";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries";

/** The thin strip on top of the public pages: whose site it is, the text size and the language. */
export function GovStrip({ dict, locale, path, withDepartment }: { dict: Dictionary; locale: Locale; path: string; withDepartment?: boolean }) {
  const p = dict.portal;
  const bar = (
    <span aria-hidden className="text-[#8f8c86]">
      |
    </span>
  );
  const other = locale === "en" ? "mr" : "en";
  return (
    <div className="flex min-h-[2.125rem] flex-wrap items-center gap-x-3.5 gap-y-1 border-b max-md:py-2 bg-background px-6 text-[0.75rem] text-muted-foreground">
      <span className="font-semibold text-foreground">{p.gov}</span>
      {bar}
      <span lang={other}>{withDepartment ? `${p.govOther} · ${p.deptOther}` : p.govOther}</span>
      <span className="ml-auto flex items-center gap-3">
        <a href="#main" className="underline hover:text-foreground">
          {p.skip}
        </a>
        {bar}
        <PlainTextSize labels={dict.textSize} />
        {bar}
        <span role="group" aria-label={dict.language.label} className="flex gap-3">
          <Link href={`/en${path}`} lang="en" aria-current={locale === "en" ? "true" : undefined} className={locale === "en" ? "font-bold text-foreground" : ""}>
            English
          </Link>
          <Link href={`/mr${path}`} lang="mr" aria-current={locale === "mr" ? "true" : undefined} className={locale === "mr" ? "font-bold text-foreground" : ""}>
            मराठी
          </Link>
        </span>
      </span>
    </div>
  );
}
