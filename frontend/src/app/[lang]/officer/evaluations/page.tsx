import { ArrowRight, Lock, Trophy } from "lucide-react";
import Link from "next/link";

import { IdTag, PageHeader } from "@/components/page-header";
import { StagePill, vsEstimate } from "@/components/results/bits";
import { StatusBadge } from "@/components/status-badge";
import { TenderFilters } from "@/components/tender-filters";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getResultTenders, rankBidders, type Outcome } from "@/lib/data";
import { fill, formatDate, formatINR, formatShortINR } from "@/lib/format";
import { matchesFilter, parseFilter } from "@/lib/tender-filters";

export async function generateMetadata() {
  return { title: (await getDictionary()).results.title };
}

/**
 * Price Evaluation: one card per tender, the same tenders as Technical Evaluation (live).
 * It counts every bidder's result; only bidders finalised as Qualified are ranked by price
 * (L1 first) once prices are recorded, sealed until then.
 */
export default async function EvaluationResultsPage({ searchParams }: PageProps<"/[lang]/officer/evaluations">) {
  const [dict, locale, all, query] = await Promise.all([getDictionary(), getLocale(), getResultTenders(), searchParams]);
  // Region and date filters, from the page address (same as Technical Evaluation)
  const filter = parseFilter(query);
  // Search looks in the reference, the name of work and the bidders' names
  const results = all.filter((t) =>
    matchesFilter({ ...t, text: [t.tender.id, t.tender.nameOfWork, ...t.bidders.map((b) => b.name)].join(" ") }, filter),
  );
  const r = dict.results;
  const words = { below: dict.common.below, above: dict.common.above };

  return (
    <>
      <PageHeader title={r.title} description={r.subtitle} />

      <div className="space-y-4">
        {all.length > 0 && (
          <TenderFilters filter={filter} regionNames={dict.regions} labels={dict.tenderFilters}
            shown={results.length} total={all.length} urlSearch={dict.tenders.searchPlaceholder} />
        )}
        {all.length === 0 && <p className="text-muted-foreground">{dict.tenders.empty}</p>}
        {all.length > 0 && results.length === 0 && (
          <p className="rounded-2xl border border-dashed p-10 text-center text-muted-foreground">{dict.common.noResults}</p>
        )}
        {results.map((result) => {
          const { tender: t, stage } = result;
          const { ranked } = rankBidders(result);
          const l1 = ranked[0];
          const count = (s: Outcome) =>
            result.bidders.filter((b) => b.technical === s).length;
          const href = `/${locale}/officer/evaluations/${result.key}`;

          return (
            <Card key={result.key}>
              <CardContent className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_20rem] lg:items-center">
                <div className="min-w-0 space-y-2.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <IdTag>{t.id}</IdTag>
                    <StagePill stage={stage} text={r.stage[stage]} />
                  </div>
                  <Link href={href} className="block text-lg leading-snug font-semibold hover:text-primary">
                    {t.nameOfWork}
                  </Link>
                  <p className="text-sm text-muted-foreground">
                    {r.estimate} {formatShortINR(t.estimatedCost, locale)} · {result.region ? dict.regions[result.region] : dict.tenderFilters.notSet} ·{" "}
                    {fill(r.bidders, { n: result.bidders.length })}
                  </p>
                  <div className="flex flex-wrap gap-2 pt-0.5">
                    {(["qualified", "clarification", "disqualified"] as const).map((s) => (
                      <StatusBadge key={s} status={s} label={`${count(s)} ${dict.status[s]}`} />
                    ))}
                    {count("pending") > 0 && <StatusBadge status="pending" label={`${count("pending")} ${dict.status.pending}`} />}
                  </div>
                  <p className="text-[13.5px] text-muted-foreground">
                    {fill(r.stageHint[stage], { date: result.award ? formatDate(result.award.date, locale) : "" })}
                  </p>
                </div>

                <div className="space-y-3 rounded-2xl bg-muted/60 p-4 ring-1 ring-border">
                  {l1 ? (
                    <>
                      <p className="flex items-center gap-1.5 text-xs font-bold tracking-wide text-muted-foreground uppercase">
                        <Trophy className="size-3.5" aria-hidden />
                        {stage === "awarded" ? r.awarded : r.lowest}
                      </p>
                      <div>
                        <p className="font-semibold leading-snug">{l1.name}</p>
                        <p className="figures text-[15px] font-bold">{formatINR(l1.quoted)}</p>
                        <p className="text-sm text-muted-foreground">{vsEstimate(l1.pct, words)}</p>
                      </div>
                    </>
                  ) : (
                    <p className="flex items-start gap-2 text-sm text-muted-foreground">
                      <Lock className="mt-0.5 size-4 shrink-0" aria-hidden />
                      {r.sealed}
                    </p>
                  )}
                  <Button asChild className="w-full">
                    <Link href={href}>
                      {r.open}
                      <ArrowRight className="size-4" aria-hidden />
                    </Link>
                  </Button>
                </div>
              </CardContent>
            </Card>
          );
        })}
      </div>
    </>
  );
}
