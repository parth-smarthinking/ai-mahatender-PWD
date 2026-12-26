import { ArrowRight, BadgeIndianRupee, ClipboardList, FileText, FolderOpen, Scale, ShieldCheck, Users } from "lucide-react";
import Link from "next/link";

import { IdTag, PageHeader } from "@/components/page-header";
import { OutcomeBars, PriceStrip, ReasonBars } from "@/features/reports/components/charts";
import { StagePill } from "@/components/results/bits";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { ABNORMALLY_LOW_PCT, getReportTenders, getResultTenders } from "@/lib/data";
import { fill, formatShortINR } from "@/lib/format";
import { reportsOverview } from "@/features/pricing/server/price-evaluation";
import { cn } from "@/lib/utils";

export async function generateMetadata() {
  return { title: (await getDictionary()).reports.title };
}

/**
 * Reports: how evaluations are going across tenders (numbers and charts), then the official
 * reports to sign for each tender. Live: the same tenders and results as Home and Price Evaluation.
 */
export default async function ReportsPage() {
  const [dict, locale, reportTenders, results] = await Promise.all([getDictionary(), getLocale(), getReportTenders(), getResultTenders()]);
  const r = dict.reports;
  const o = reportsOverview(results);
  const words = { below: dict.common.below, above: dict.common.above };
  const qualifiedPct = o.bidders ? `${Math.round((o.qualified / o.bidders) * 100)}%` : "–";

  const kpis = [
    { label: r.kpi.tenders, value: String(o.tenders), sub: null, Icon: FolderOpen, tone: "clay-blue" },
    { label: r.kpi.bidders, value: String(o.bidders), sub: null, Icon: Users, tone: "clay-indigo" },
    { label: r.kpi.qualified, value: qualifiedPct, sub: fill(r.kpi.qualifiedOf, { q: o.qualified, n: o.bidders }), Icon: ShieldCheck, tone: "clay-teal" },
    {
      label: r.kpi.savings,
      value: o.savings === null ? "–" : formatShortINR(o.savings, locale),
      sub: o.avgL1Pct === null ? r.kpi.savingsHint : `${r.kpi.avgL1}: ${fill(o.avgL1Pct <= 0 ? words.below : words.above, { pct: Math.abs(o.avgL1Pct).toFixed(1) })}`,
      Icon: BadgeIndianRupee,
      tone: "clay-coral",
    },
  ];

  return (
    <>
      <PageHeader title={r.title} description={r.subtitle} />

      <div className="space-y-6">
        {/* ---------------------------------------------------- headline numbers */}
        <dl className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          {kpis.map(({ label, value, sub, Icon, tone }) => (
            <div key={label} className={cn("clay-card flex flex-col gap-3 p-5", tone)}>
              <dt className="flex items-center gap-3 text-sm leading-snug font-semibold">
                <span className="clay-icon size-10">
                  <Icon className="size-5" aria-hidden />
                </span>
                {label}
              </dt>
              <dd className="mt-auto space-y-1">
                <span className="figures block text-4xl leading-none font-extrabold tracking-tight">{value}</span>
                {sub && <span className="block text-[13px] leading-snug opacity-85">{sub}</span>}
              </dd>
            </div>
          ))}
        </dl>

        {/* ---------------------------------------------------- charts */}
        <div className="grid gap-6 lg:grid-cols-2">
          <ChartCard title={r.outcomes.title} hint={r.outcomes.hint}>
            {o.outcomes.length ? <OutcomeBars rows={o.outcomes} labels={dict.status} /> : <Nothing text={r.empty.outcomes} />}
          </ChartCard>
          <ChartCard title={r.rejections.title} hint={r.rejections.hint}>
            {o.reasons.length ? (
              <ReasonBars rows={o.reasons} countLabel={r.rejections.count} locale={locale} />
            ) : (
              <Nothing text={r.empty.reasons} />
            )}
          </ChartCard>
        </div>

        <ChartCard title={r.prices.title} hint={r.prices.hint}>
          {o.spreads.length ? <PriceStrip
            rows={o.spreads}
            lowPct={ABNORMALLY_LOW_PCT}
            labels={{
              ...r.prices,
              bidder: dict.common.bidder,
              quoted: dict.common.quoted,
              vsEstimate: dict.common.vsEstimate,
            }}
            words={words}
          /> : <Nothing text={r.empty.prices} />}
        </ChartCard>

        {/* ---------------------------------------------------- reports to sign */}
        <section aria-labelledby="docs" className="space-y-3">
          <div>
            <h2 id="docs" className="text-lg font-bold">{r.docs.title}</h2>
            <p className="text-sm text-muted-foreground">{r.docs.hint}</p>
          </div>
          <div className="grid gap-4 lg:grid-cols-3">
            {results.map(({ key, tender: t, stage }) => {
              const report = reportTenders.find((x) => x.reference === t.id);
              return (
                <Card key={key}>
                  <CardContent className="flex h-full flex-col gap-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <IdTag>{t.id}</IdTag>
                      <StagePill stage={stage} text={dict.results.stage[stage]} />
                    </div>
                    <p className="leading-snug font-semibold">{t.nameOfWork}</p>
                    <div className="mt-auto space-y-2 pt-1">
                      {report ? (
                        <>
                          <Button asChild variant="outline" className="w-full justify-start">
                            <Link href={`/${locale}/officer/reports/${report.id}/technical`}>
                              <ClipboardList className="size-4" aria-hidden />
                              {r.technical.title}
                            </Link>
                          </Button>
                          <Button asChild variant="outline" className="w-full justify-start">
                            <Link href={`/${locale}/officer/reports/${report.id}/comparative`}>
                              <Scale className="size-4" aria-hidden />
                              {r.comparative.title}
                            </Link>
                          </Button>
                        </>
                      ) : (
                        // A real tender's report is made on its own page ("Generate report")
                        <Button asChild variant="outline" className="w-full justify-start">
                          <Link href={`/${locale}/officer/tenders/${key}`}>
                            <FileText className="size-4" aria-hidden />
                            {r.docs.openTender}
                          </Link>
                        </Button>
                      )}
                      <Link
                        href={`/${locale}/officer/evaluations/${key}`}
                        className="inline-flex items-center gap-1.5 text-sm font-semibold text-primary hover:underline"
                      >
                        {dict.results.open}
                        <ArrowRight className="size-4" aria-hidden />
                      </Link>
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        </section>
      </div>
    </>
  );
}

function Nothing({ text }: { text: string }) {
  return <p className="rounded-xl bg-muted/60 px-4 py-6 text-center text-sm text-muted-foreground">{text}</p>;
}

function ChartCard({ title, hint, children }: { title: string; hint: string; children: React.ReactNode }) {
  return (
    <Card>
      <CardContent className="space-y-4">
        <div>
          <h2 className="font-bold">{title}</h2>
          <p className="text-sm text-muted-foreground">{hint}</p>
        </div>
        {children}
      </CardContent>
    </Card>
  );
}
