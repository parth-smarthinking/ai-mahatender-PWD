import Link from "next/link";

import { getDictionary, getLocale } from "@/i18n/dictionaries";

/** Shown when a page calls notFound() (a deleted tender or bidder) and for unknown addresses. */
export default async function OfficerNotFound() {
  const [dict, locale] = await Promise.all([getDictionary(), getLocale()]);
  const e = dict.errorPage;
  return (
    <section className="rg-section max-w-[60rem]">
      <div className="rg-head">
        <h1 className="rg-h2">{e.notFoundTitle}</h1>
      </div>
      <div className="flex flex-col items-start gap-3.5 p-4">
        <p className="text-[0.8125rem] leading-[1.6] text-[#3a3935]">{e.notFoundHint}</p>
        <Link href={`/${locale}/officer`} className="rg-btn">
          {e.home}
        </Link>
      </div>
    </section>
  );
}
