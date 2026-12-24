import { FileText, Lock, Scale, Sparkles } from "lucide-react";
import { notFound } from "next/navigation";

import { IdTag, PageHeader } from "@/components/page-header";
import { AiLabelPill, NoteRow, vsEstimate } from "@/components/results/bits";
import { CriterionBadge, Pill, StatusBadge } from "@/components/status-badge";
import { Card, CardContent } from "@/components/ui/card";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getResultTender, rankBidders } from "@/lib/data";
import { fill, formatINR, tr } from "@/lib/format";

export async function generateMetadata({ params }: PageProps<"/[lang]/officer/evaluations/[ref]/[bidder]">) {
  const { ref, bidder } = await params;
  const result = await getResultTender(ref);
  const name = result?.bidders.find((b) => b.code === bidder)?.name;
  return { title: `${name ?? bidder} · ${result?.tender.id ?? ref}` };
}

/** Why a bidder is where it is: its price position, the AI's assessment, and its document check. */
export default async function BidderResultPage({ params }: PageProps<"/[lang]/officer/evaluations/[ref]/[bidder]">) {
  const { ref, bidder: code } = await params;
  const result = await getResultTender(ref);
  const bidder = result?.bidders.find((b) => b.code === code);
  if (!result || !bidder) notFound(); // deleted, or withdrawn
  const [dict, locale] = await Promise.all([getDictionary(), getLocale()]);
  const r = dict.results;
  const words = { below: dict.common.below, above: dict.common.above };
  const { ranked } = rankBidders(result);
  const rankedSelf = ranked.find((b) => b.code === code);
  const a = bidder.assessment;
  const title = (c: string) => result.criteria.find((x) => x.code === c)?.title;
  const met = bidder.checks.filter((c) => c.status === "met").length;

  return (
    <>
      <PageHeader
        back={{ href: `/${locale}/officer/evaluations/${result.key}`, label: result.tender.id }}
        eyebrow={
          <>
            <IdTag>{result.tender.id}</IdTag>
            <StatusBadge status={bidder.technical} label={dict.status[bidder.technical]} />
            {rankedSelf && <Pill tone="info" label={`L${rankedSelf.rank}`} />}
          </>
        }
        title={bidder.name}
        description={[bidder.city, result.tender.nameOfWork].filter(Boolean).join(" · ")}
      />

      <div className="grid items-start gap-6 xl:grid-cols-2">
        <div className="min-w-0 space-y-6">
          {/* ---------------------------------------------------- position */}
          <Card>
            <CardContent className="space-y-3">
              <h2 className="flex items-center gap-2 font-bold">
                <Scale className="size-[18px] text-primary" aria-hidden />
                {r.why}
              </h2>
              {rankedSelf ? (
                <>
                  <p className="text-[15px]">{fill(r.positionRanked, { n: rankedSelf.rank, total: ranked.length })}</p>
                  <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                    <Fact label={r.row.quoted} value={formatINR(rankedSelf.quoted)} />
                    <Fact label={r.row.vsEstimate} value={vsEstimate(rankedSelf.pct, words)} />
                    <Fact label={r.row.diffL1} value={rankedSelf.diffL1 ? `+${formatINR(rankedSelf.diffL1)}` : "—"} />
                  </dl>
                  {rankedSelf.rank === 1 && result.stage === "financial" && (
                    <p className="text-sm text-muted-foreground">{r.decisionPending}</p>
                  )}
                </>
              ) : bidder.isFinal && bidder.technical === "qualified" ? (
                <p className="flex items-start gap-2 text-[15px]">
                  <Lock className="mt-1 size-4 shrink-0" aria-hidden />
                  {r.positionSealed}
                </p>
              ) : (
                <p className="text-[15px]">
                  <span className="font-semibold">{r.notRanked}.</span> {!bidder.isFinal && r.notFinal} {bidder.mainReason && tr(bidder.mainReason, locale)}
                </p>
              )}
            </CardContent>
          </Card>

          {/* ---------------------------------------------------- AI assessment */}
          {a && (
            <Card>
              <CardContent className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="flex items-center gap-2 font-bold">
                    <Sparkles className="size-[18px] text-[#0f6e68]" aria-hidden />
                    {r.aiTitle}
                  </h2>
                  <AiLabelPill label={a.label} text={r.ai[a.label]} />
                </div>
                <p className="text-sm text-muted-foreground">{r.aiHint}</p>
                <div className="space-y-4">
                  <NoteRow title={r.row.similarWork} note={a.similarWork} levelText={r.level[a.similarWork.level]} locale={locale} />
                  <NoteRow title={r.row.capacity} note={a.capacity} levelText={r.level[a.capacity.level]} locale={locale} />
                  {a.price && <NoteRow title={r.row.price} note={a.price} levelText={r.level[a.price.level]} locale={locale} />}
                </div>
                <div className="border-t pt-3">
                  <p className="text-sm font-semibold">{r.concerns}</p>
                  {a.concerns.length ? (
                    <ul className="mt-1 list-disc space-y-1 pl-5 text-[14.5px] text-muted-foreground">
                      {a.concerns.map((c) => <li key={c.en}>{tr(c, locale)}</li>)}
                    </ul>
                  ) : (
                    <p className="mt-1 text-[14.5px] text-muted-foreground">{r.noConcerns}</p>
                  )}
                </div>
              </CardContent>
            </Card>
          )}
        </div>

        {/* ------------------------------------------------------ document check */}
        <Card>
          <CardContent className="space-y-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 className="font-bold">{r.checksTitle}</h2>
              <span className="text-sm text-muted-foreground">{fill(r.checksCount, { met, total: bidder.checks.length })}</span>
            </div>
            <ul className="divide-y">
              {bidder.checks.map((c) => {
                const name = title(c.code);
                return (
                  <li key={c.code} className="space-y-1.5 py-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold">{c.code} · {name ? tr(name, locale) : c.code}</span>
                      <CriterionBadge status={c.status} label={dict.criterionStatus[c.status]} />
                    </div>
                    <p className="text-[14.5px] leading-relaxed text-muted-foreground">{tr(c.reason, locale)}</p>
                    {c.source && (
                      <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
                        <FileText className="size-3.5" aria-hidden />
                        {c.source.file} · {dict.common.page} {c.source.page}
                      </p>
                    )}
                  </li>
                );
              })}
            </ul>
          </CardContent>
        </Card>
      </div>
    </>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl bg-muted/60 p-3 ring-1 ring-border">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="figures font-semibold">{value}</dd>
    </div>
  );
}
