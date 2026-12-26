import { ChevronRight, Gavel, Lock, TriangleAlert, Trophy } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { IdTag, PageHeader } from "@/components/page-header";
import { PricePanel } from "@/features/pricing/components/price-panel";
import { RankedActions } from "@/features/pricing/components/ranked-actions";
import { AiLabelPill, LevelMark, StagePill, vsEstimate } from "@/components/results/bits";
import { Pill, StatusBadge } from "@/components/status-badge";
import { Card, CardContent } from "@/components/ui/card";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getCurrentUser } from "@/lib/auth";
import { getResultTender, rankBidders } from "@/lib/data";
import { fill, formatDate, formatDateTime, formatINR, tr } from "@/lib/format";
import { getPriceState } from "@/features/pricing/server/queries";
import { cn } from "@/lib/utils";

export async function generateMetadata({ params }: PageProps<"/[lang]/officer/evaluations/[ref]">) {
  const { ref } = await params;
  const result = await getResultTender(ref);
  return { title: `${result?.tender.id ?? ref} · ${(await getDictionary()).results.title}` };
}

/** One tender's results: qualified bidders ranked by price, the officer's decision, a comparison, and the bidders not ranked. */
export default async function TenderResultsPage({ params }: PageProps<"/[lang]/officer/evaluations/[ref]">) {
  const { ref } = await params;
  const result = await getResultTender(ref);
  if (!result) notFound(); // deleted, or never existed
  const [dict, locale, user, price] = await Promise.all([getDictionary(), getLocale(), getCurrentUser(), getPriceState(result.key)]);
  const r = dict.results;
  const p = dict.priceEval;
  const canEdit = user?.role === "admin" || user?.role === "tender_officer";
  const ranking = price?.ranking ?? null;
  const labelOf = new Map(ranking?.order.map((o) => [o.bid_id, o.label]));
  const rupees = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const money = (v: string | null) => (v === null ? null : rupees.format(Number(v)));
  const words = { below: dict.common.below, above: dict.common.above };
  const { tender: t, stage } = result;
  const { ranked, sealed, others } = rankBidders(result);
  const base = `/${locale}/officer/evaluations/${result.key}`;
  const assessed = ranked.some((b) => b.assessment); // else the AI rows would only show dashes
  const metCount = (codes: { status: string }[]) => codes.filter((c) => c.status === "met").length;

  return (
    <>
      <PageHeader
        back={{ href: `/${locale}/officer/evaluations`, label: r.title }}
        eyebrow={
          <>
            <IdTag>{t.id}</IdTag>
            <StagePill stage={stage} text={r.stage[stage]} />
          </>
        }
        title={t.nameOfWork}
        description={`${r.estimate} ${formatINR(t.estimatedCost)} · ${result.region ? dict.regions[result.region] : dict.tenderFilters.notSet} · ${fill(r.bidders, { n: result.bidders.length })}`}
      />

      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="min-w-0 space-y-6">
          {/* ---------------------------------------------------- ranking (or sealed prices) */}
          <section aria-labelledby="ranking" className="space-y-3">
            <div>
              <h2 id="ranking" className="text-lg font-bold">{r.ranking}</h2>
              <p className="text-sm text-muted-foreground">{ranked.length ? r.rankingHint : r.sealedHint}</p>
              {ranking && (
                <p className="mt-1 text-sm text-muted-foreground">
                  {fill(p.rankedBy, { name: ranking.by, when: formatDateTime(ranking.at, locale) })}
                </p>
              )}
            </div>

            {ranking?.stale && (
              <p role="alert" className="flex items-start gap-2 rounded-xl bg-warning-soft p-3 text-sm text-warning">
                <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
                {p.stale}
              </p>
            )}

            {ranked.length > 0 ? (
              <ol className="space-y-2.5">
                {ranked.map((b) => {
                  const awarded = result.award?.bidderCode === b.code;
                  const first = b.rank === 1;
                  return (
                    <li key={b.code}>
                      <Link
                        href={`${base}/${b.code}`}
                        className={cn(
                          "group flex flex-wrap items-center gap-x-4 gap-y-2 rounded-2xl border bg-card p-4 shadow-[0_6px_16px_-12px_rgb(15_23_42/30%)] transition-colors hover:border-foreground/25",
                          first && "border-primary/30 ring-1 ring-primary/15",
                        )}
                      >
                        <span
                          className={cn(
                            "grid size-12 shrink-0 place-items-center rounded-xl text-[15px] font-extrabold",
                            first ? "bg-[linear-gradient(160deg,#a02a3e,#8e1f32)] text-white" : "bg-muted text-foreground",
                          )}
                        >
                          {labelOf.get(b.code)?.replace(" (tie)", "") ?? `L${b.rank}`}
                        </span>
                        <span className="min-w-0 flex-1 basis-56">
                          <span className="flex flex-wrap items-center gap-2">
                            <span className="font-semibold">{b.name}</span>
                            {first && (
                              <Pill tone="success" Icon={awarded ? Trophy : undefined} label={awarded ? r.awarded : r.recommended} />
                            )}
                            {labelOf.get(b.code)?.endsWith("(tie)") && <Pill tone="warning" label={p.tie} />}
                          </span>
                          <span className="block text-sm text-muted-foreground">{b.city}</span>
                        </span>
                        <span className="text-right">
                          <span className="figures block text-[17px] font-bold">{formatINR(b.quoted)}</span>
                          <span className="block text-sm text-muted-foreground">
                            {vsEstimate(b.pct, words)}
                            {b.diffL1 > 0 && ` · +${formatINR(b.diffL1)}`}
                          </span>
                        </span>
                        <span className="flex items-center gap-2">
                          {b.assessment && <AiLabelPill label={b.assessment.label} text={r.ai[b.assessment.label]} />}
                          <ChevronRight className="size-5 text-muted-foreground transition-transform group-hover:translate-x-0.5" aria-hidden />
                        </span>
                      </Link>
                    </li>
                  );
                })}
              </ol>
            ) : price && price.bidders.length > 0 ? (
              <PricePanel
                tenderId={result.key}
                rows={price.bidders.map((b) => ({
                  bidId: b.bid_id,
                  company: b.company,
                  bidRef: b.official_bid_id,
                  total: money(b.total),
                  file: b.file,
                }))}
                itemCount={price.items.filter((i) => i.qty !== null).length}
                blocker={price.rank_blocker}
                canRank={price.can_rank}
                canEdit={canEdit}
                labels={p.panel}
              />
            ) : (
              <Card>
                <CardContent className="space-y-3">
                  <p className="flex items-center gap-2 font-semibold">
                    <Lock className="size-4" aria-hidden />
                    {r.sealed}
                  </p>
                  <ul className="divide-y">
                    {sealed.map((b) => (
                      <li key={b.code}>
                        <Link href={`${base}/${b.code}`} className="flex items-center gap-3 py-2.5 hover:text-primary">
                          <StatusBadge status="qualified" label={dict.status.qualified} />
                          <span className="flex-1 font-semibold">{b.name}</span>
                          {b.assessment && <AiLabelPill label={b.assessment.label} text={r.ai[b.assessment.label]} />}
                          <ChevronRight className="size-4 text-muted-foreground" aria-hidden />
                        </Link>
                      </li>
                    ))}
                  </ul>
                </CardContent>
              </Card>
            )}
          </section>

          {/* ---------------------------------------------------- side-by-side comparison */}
          {ranked.length > 1 && (
            <section aria-labelledby="compare" className="space-y-3">
              <h2 id="compare" className="text-lg font-bold">{r.compare}</h2>
              <div className="overflow-x-auto rounded-2xl border bg-card">
                <table className="w-full min-w-[40rem] text-sm">
                  <thead>
                    <tr className="border-b bg-muted/50 text-left">
                      <th scope="col" className="w-44 p-3 font-semibold text-muted-foreground" />
                      {ranked.map((b) => (
                        <th key={b.code} scope="col" className="p-3 align-bottom font-semibold">
                          <span className="text-xs text-muted-foreground">{labelOf.get(b.code) ?? `L${b.rank}`}</span>
                          <Link href={`${base}/${b.code}`} className="block leading-snug hover:text-primary">{b.name}</Link>
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    <Row label={r.row.quoted}>{ranked.map((b) => <td key={b.code} className="figures p-3 font-semibold">{formatINR(b.quoted)}</td>)}</Row>
                    <Row label={r.row.vsEstimate}>{ranked.map((b) => <td key={b.code} className="p-3">{vsEstimate(b.pct, words)}</td>)}</Row>
                    <Row label={r.row.diffL1}>{ranked.map((b) => <td key={b.code} className="figures p-3">{b.diffL1 ? `+${formatINR(b.diffL1)}` : "—"}</td>)}</Row>
                    <Row label={r.row.checks}>
                      {ranked.map((b) => <td key={b.code} className="p-3">{fill(r.checksCount, { met: metCount(b.checks), total: b.checks.length })}</td>)}
                    </Row>
                    {assessed && (["similarWork", "capacity", "price"] as const).map((k) => (
                      <Row key={k} label={r.row[k]}>
                        {ranked.map((b) => {
                          const n = b.assessment?.[k];
                          return <td key={b.code} className="p-3">{n ? <LevelMark level={n.level} text={r.level[n.level]} /> : "—"}</td>;
                        })}
                      </Row>
                    ))}
                    {assessed && (
                      <Row label={r.row.ai}>
                        {ranked.map((b) => (
                          <td key={b.code} className="p-3">{b.assessment ? <AiLabelPill label={b.assessment.label} text={r.ai[b.assessment.label]} /> : "—"}</td>
                        ))}
                      </Row>
                    )}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {/* ---------------------------------------------------- not ranked */}
          {others.length > 0 && (
            <section aria-labelledby="others" className="space-y-3">
              <div>
                <h2 id="others" className="text-lg font-bold">{r.notRanked}</h2>
                <p className="text-sm text-muted-foreground">{r.notRankedHint}</p>
              </div>
              <ul className="space-y-2">
                {others.map((b) => {
                  const why = [!b.isFinal && r.notFinal, b.mainReason && tr(b.mainReason, locale)].filter(Boolean).join(" ");
                  return (
                  <li key={b.code}>
                    <Link href={`${base}/${b.code}`} className="flex flex-wrap items-center gap-x-3 gap-y-1.5 rounded-2xl border border-dashed bg-card/60 p-3.5 hover:border-foreground/25">
                      <StatusBadge status={b.technical} label={dict.status[b.technical]} />
                      <span className="font-semibold">{b.name}</span>
                      {why && <span className="basis-full text-sm text-muted-foreground sm:basis-auto sm:flex-1">{why}</span>}
                      <ChevronRight className="ml-auto size-4 text-muted-foreground" aria-hidden />
                    </Link>
                  </li>
                  );
                })}
              </ul>
            </section>
          )}
        </div>

        {/* ------------------------------------------------------ decision */}
        <aside className="space-y-4 xl:sticky xl:top-6">
          <Card>
            <CardContent className="space-y-3">
              <h2 className="flex items-center gap-2 font-bold">
                <Gavel className="size-[18px] text-primary" aria-hidden />
                {r.decision}
              </h2>
              <p className="text-sm font-medium">{fill(r.stageHint[stage], { date: result.award ? formatDate(result.award.date, locale) : "" })}</p>
              <p className="text-sm leading-relaxed text-muted-foreground">
                {stage === "awarded" ? tr(result.award!.note, locale) : stage === "financial" ? r.decisionPending : r.decisionSealed}
              </p>
              {ranked[0] && (
                <div className="rounded-xl bg-muted/60 p-3 ring-1 ring-border">
                  <p className="text-xs font-bold tracking-wide text-muted-foreground uppercase">{stage === "awarded" ? r.awarded : r.lowest}</p>
                  <p className="font-semibold">{ranked[0].name}</p>
                  <p className="figures text-sm">{formatINR(ranked[0].quoted)} · {vsEstimate(ranked[0].pct, words)}</p>
                </div>
              )}
              {ranking && canEdit && (
                <>
                  <p className="text-sm text-muted-foreground">{p.downloadHint}</p>
                  <RankedActions tenderId={result.key} canDownload={!ranking.stale} labels={p.actions} />
                </>
              )}
            </CardContent>
          </Card>
        </aside>
      </div>
    </>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <tr>
      <th scope="row" className="p-3 text-left font-medium text-muted-foreground">{label}</th>
      {children}
    </tr>
  );
}
