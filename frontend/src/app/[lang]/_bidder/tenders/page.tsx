import { PageHeader } from "@/components/page-header";
import { TenderSearch } from "@/components/tender-search";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { listPublishedTenders } from "@/lib/bidder-api";
import { formatDate, formatShortINR } from "@/lib/format";
import { indiaDate } from "@/lib/tenders-api";

export async function generateMetadata() {
  return { title: (await getDictionary()).bidderTenders.title };
}

/** Published tenders, live from the backend (bidders never see drafts). */
export default async function FindTendersPage() {
  const [dict, locale, tenders] = await Promise.all([getDictionary(), getLocale(), listPublishedTenders()]);

  const rows = tenders.map((t) => ({
    id: t.id,
    href: `/${locale}/bidder/tenders/${t.id}`,
    reference: t.reference_no,
    name: t.title,
    estimatedCost: Number(t.estimated_cost),
    cost: formatShortINR(Number(t.estimated_cost), locale),
    bidEnd: t.bid_submission_end ? formatDate(indiaDate(t.bid_submission_end), locale) : "—",
  }));

  return (
    <>
      <PageHeader title={dict.bidderTenders.title} description={dict.bidderTenders.subtitle} />
      <TenderSearch
        rows={rows}
        locale={locale}
        labels={{
          ...dict.bidderTenders,
          estimatedCost: dict.common.estimatedCost,
          bidEnd: dict.common.bidEnd,
          noResults: dict.common.noResults,
        }}
      />
    </>
  );
}
