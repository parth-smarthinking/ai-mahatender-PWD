import { FileSearch, Info } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ActionButton } from "@/components/action-button";
import { IdTag, PageHeader } from "@/components/page-header";
import { Pill } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ValueList } from "@/components/value-list";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { startPrecheck } from "@/lib/bidder-actions";
import { getMyCompany, getPublishedTender } from "@/lib/bidder-api";
import { fill, formatDate, formatINR } from "@/lib/format";
import { indiaDate, isUuid } from "@/lib/tenders-api";

// Plain type while parked: PageProps<"/[lang]/bidder/..."> only exists for live routes.
type IdParams = { params: Promise<{ lang: string; id: string }> };


export async function generateMetadata({ params }: IdParams) {
  const { id } = await params;
  return { title: (isUuid(id) && (await getPublishedTender(id))?.reference_no) || "Tender" };
}

/** One published tender: key facts, what each criterion requires, which documents to upload. */
export default async function BidderTenderPage({ params }: IdParams) {
  const { id } = await params;
  if (!isUuid(id)) notFound();
  const [dict, locale, tender, company] = await Promise.all([getDictionary(), getLocale(), getPublishedTender(id), getMyCompany()]);
  if (!tender) notFound();

  const bt = dict.bidderTenders;
  const p = dict.precheck;
  const docLabel = (t: string) => (t in dict.docTypes ? dict.docTypes[t as keyof typeof dict.docTypes] : t);
  const documents = [...new Set(tender.criteria.flatMap((c) => c.documents_needed))];

  const facts = [
    { label: dict.common.estimatedCost, value: formatINR(Number(tender.estimated_cost)) },
    { label: dict.common.emd, value: tender.emd_amount ? formatINR(Number(tender.emd_amount)) : "—" },
    { label: dict.common.completion, value: tender.completion_months ? fill(dict.common.months, { n: tender.completion_months }) : "—" },
    { label: dict.common.bidEnd, value: tender.bid_submission_end ? formatDate(indiaDate(tender.bid_submission_end), locale) : "—" },
  ];

  return (
    <>
      <PageHeader
        back={{ href: `/${locale}/bidder/tenders`, label: dict.nav.findTenders }}
        eyebrow={<IdTag>{tender.reference_no}</IdTag>}
        title={tender.title}
        actions={
          company ? (
            <ActionButton
              action={startPrecheck}
              fields={{ locale, tender_id: tender.id }}
              label={bt.goCheck}
              icon={<FileSearch className="size-5" aria-hidden />}
              errors={dict.actionErrors}
            />
          ) : (
            <Button asChild size="lg">
              <Link href={`/${locale}/bidder/check`}>
                <FileSearch className="size-5" aria-hidden />
                {p.firm.title}
              </Link>
            </Button>
          )
        }
      />

      <div className="grid gap-6 lg:grid-cols-5">
        <section className="space-y-4 lg:col-span-3">
          <h2 className="text-xl font-semibold">{bt.criteriaTitle}</h2>
          <p className="text-sm text-muted-foreground">{tender.criteria_source === "template" ? p.templateNote : bt.criteriaFromOfficer}</p>
          <ol className="space-y-3">
            {tender.criteria.map((c) => (
              <li key={c.code} className="space-y-3 rounded-2xl border bg-card p-4 shadow-xs">
                <div className="flex items-start gap-3">
                  <span className="grid h-8 min-w-10 place-items-center rounded-lg bg-secondary px-2 font-mono text-sm font-bold text-primary">
                    {c.code}
                  </span>
                  <p className="pt-1 font-medium">{c.title}</p>
                </div>
                {Object.keys(c.thresholds).length > 0 && (
                  <div className="rounded-xl bg-muted/60 p-3">
                    <ValueList values={c.thresholds} locale={locale} names={dict.valueNames} />
                  </div>
                )}
                {c.documents_needed.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {c.documents_needed.map((t) => (
                      <Pill key={t} tone="info" label={docLabel(t)} />
                    ))}
                  </div>
                )}
              </li>
            ))}
          </ol>
        </section>

        <div className="space-y-6 lg:col-span-2">
          <Card>
            <CardHeader>
              <CardTitle>{dict.tenderDetail.keyFacts}</CardTitle>
            </CardHeader>
            <CardContent>
              <dl className="grid grid-cols-2 gap-x-6 gap-y-4">
                {facts.map((f) => (
                  <div key={f.label}>
                    <dt className="text-sm text-muted-foreground">{f.label}</dt>
                    <dd className="mt-1 font-semibold">{f.value}</dd>
                  </div>
                ))}
              </dl>
            </CardContent>
          </Card>
          {documents.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle>{bt.documentsTitle}</CardTitle>
              </CardHeader>
              <CardContent>
                <ul className="list-disc space-y-1 pl-5 text-[15px]">
                  {documents.map((t) => (
                    <li key={t}>{docLabel(t)}</li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          )}
          <p className="flex items-start gap-3 rounded-2xl bg-info-soft p-5 text-[15px] text-info">
            <Info className="mt-0.5 size-5 shrink-0" aria-hidden />
            {bt.submitNote}
          </p>
        </div>
      </div>
    </>
  );
}
