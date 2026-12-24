import { FilePlus2, Upload } from "lucide-react";
import Link from "next/link";

import { PageHeader } from "@/components/page-header";
import { TenderList } from "@/components/tender-list";
import { Button } from "@/components/ui/button";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getCurrentUser } from "@/lib/auth";
import { getOfficerTenders } from "@/lib/data";
import { fill, formatDate, formatShortINR } from "@/lib/format";

export async function generateMetadata() {
  return { title: (await getDictionary()).tenders.title };
}

/** Live list from the backend: GET /api/v1/tenders (your department's tenders). */
export default async function TendersPage() {
  const [dict, locale, tenders, user] = await Promise.all([
    getDictionary(),
    getLocale(),
    getOfficerTenders(),
    getCurrentUser(),
  ]);
  const base = `/${locale}/officer`;
  const canCreate = user?.role === "admin" || user?.role === "tender_officer";

  // Format on the server; the client list only filters ready-made rows.
  const rows = tenders.map((t) => ({
    id: t.id,
    href: `${base}/tenders/${t.id}`,
    reference: t.reference,
    name: t.title,
    status: t.status,
    statusLabel: dict.tenderStatus[t.status],
    source: t.source,
    cost: formatShortINR(t.estimatedCost, locale),
    bidEnd: t.bidEnd ? formatDate(t.bidEnd, locale) : dict.tenders.noBidEnd,
    extra: fill(dict.tenders.createdOn, { date: formatDate(t.createdAt, locale) }),
    region: t.region,
    bidEndDate: t.bidEnd,
    createdAt: t.createdAt,
  }));

  return (
    <>
      <PageHeader
        title={dict.tenders.title}
        description={user?.office ? fill(dict.tenders.subtitle, { office: user.office[locale] }) : dict.tenders.subtitleAll}
        actions={
          canCreate && (
            <div className="flex flex-wrap gap-2">
              <Button asChild size="lg" variant="outline">
                <Link href={`${base}/tenders/upload`}>
                  <Upload className="size-5" aria-hidden />
                  {dict.tenders.uploadTender}
                </Link>
              </Button>
              <Button asChild size="lg">
                <Link href={`${base}/tenders/new`}>
                  <FilePlus2 className="size-5" aria-hidden />
                  {dict.newTender.title}
                </Link>
              </Button>
            </div>
          )
        }
      />
      <TenderList
        rows={rows}
        labels={{
          searchPlaceholder: dict.tenders.searchPlaceholder,
          all: dict.common.all,
          noResults: dict.common.noResults,
          empty: dict.tenders.empty,
          status: dict.tenderStatus,
          estimatedCost: dict.common.estimatedCost,
          bidEnd: dict.common.bidEnd,
          sources: dict.tenders.source,
          allSources: dict.tenders.allSources,
          filters: dict.tenderFilters,
          regionNames: dict.regions,
        }}
      />
    </>
  );
}
