import {
  AlertTriangle,
  ArrowRight,
  CalendarClock,
  CircleCheck,
  FilePenLine,
  FolderOpen,
  Inbox,
  IndianRupee,
  TrendingDown,
  Users,
} from "lucide-react";
import Link from "next/link";

import { IdTag } from "@/components/page-header";
import { BidStateBadge, OverallBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { bidOutcome, getAttentionItems, getLiveEvaluations, getOfficerTenders, type Outcome } from "@/lib/data";
import { getCurrentUser } from "@/lib/auth";
import { fill, formatDate, formatShortINR } from "@/lib/format";
import { cn } from "@/lib/utils";

export async function generateMetadata() {
  return { title: (await getDictionary()).welcome.officer.title };
}

const barColour: Record<Outcome, string> = {
  qualified: "bg-success",
  clarification: "bg-warning",
  disqualified: "bg-danger",
  pending: "bg-muted-foreground/30",
};

/** Live: tenders, evaluations and opened prices, all from the backend. */
export default async function OfficerHome() {
  const [dict, locale, user, tenders] = await Promise.all([getDictionary(), getLocale(), getCurrentUser(), getOfficerTenders()]);
  const live = await getLiveEvaluations(tenders);
  const attention = await getAttentionItems(live);
  const o = dict.officer;
  const base = `/${locale}/officer`;
  const allBids = live.flatMap((p) => p.evaluation.bids);
  const active = tenders.filter((t) => !["awarded", "cancelled", "evaluated"].includes(t.status));

  const stats = [
    { label: o.stats.activeTenders, value: active.length, Icon: FolderOpen, tone: "clay-blue" },
    { label: o.stats.bidsReceived, value: allBids.length, Icon: Users, tone: "clay-indigo" },
    { label: o.stats.needAttention, value: attention.length, Icon: AlertTriangle, tone: "clay-coral" },
    {
      label: o.stats.qualified,
      value: allBids.filter((b) => bidOutcome(b) === "qualified").length,
      Icon: CircleCheck,
      tone: "clay-teal",
    },
  ];

  return (
    <div className="space-y-7">
      <header className="space-y-1">
        <p className="text-[12px] tracking-[0.14em] text-muted-foreground uppercase font-bold">{user?.office?.[locale] ?? dict.welcome.officer.title}</p>
        <h1 className="font-display text-[2rem] leading-tight font-extrabold tracking-tight">{o.greeting}</h1>
        <p className="max-w-2xl text-[15px] text-muted-foreground">{o.intro}</p>
      </header>

      {/* At-a-glance numbers: four moulded clay cards, the figures are the hero */}
      <dl className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {stats.map(({ label, value, Icon, tone }) => (
          <div key={label} className={cn("clay-card flex flex-col gap-4 p-5", tone)}>
            <dt className="flex items-center gap-3 text-sm leading-snug font-semibold">
              <span className="clay-icon size-10">
                <Icon className="size-5" aria-hidden />
              </span>
              {label}
            </dt>
            <dd className="figures mt-auto text-5xl leading-none font-extrabold tracking-tight">{value}</dd>
          </div>
        ))}
      </dl>

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Tenders under evaluation */}
        <section className="space-y-4 lg:col-span-2">
          <h2 className="font-display text-2xl font-extrabold tracking-tight">{o.tenders.title}</h2>
          {live.length === 0 && <p className="text-muted-foreground">{o.attention.empty}</p>}
          {live.map(({ tender: t, evaluation: { bids } }) => {
            const counts = (["qualified", "clarification", "disqualified", "pending"] as const).map((s) => ({
              status: s,
              n: bids.filter((b) => bidOutcome(b) === s).length,
            }));
            return (
              <Card key={t.id}>
                <CardHeader>
                  <IdTag>{t.reference}</IdTag>
                  <CardTitle className="text-lg leading-snug">
                    <Link href={`${base}/tenders/${t.id}`} className="hover:underline">
                      {t.title}
                    </Link>
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-6">
                  <dl className="grid grid-cols-3 divide-x divide-primary/10 rounded-xl bg-accent/60 [&>*]:px-4 [&>*]:py-3">
                    <Fact Icon={IndianRupee} label={o.tenders.estimated} value={formatShortINR(t.estimatedCost, locale)} />
                    <Fact Icon={CalendarClock} label={o.tenders.bidEnd} value={t.bidEnd ? formatDate(t.bidEnd, locale) : "—"} />
                    <Fact Icon={Inbox} label={o.tenders.bids} value={String(bids.length)} />
                  </dl>

                  <div>
                    <h3 className="mb-3 text-sm font-semibold">{o.tenders.result}</h3>
                    <div className="flex h-2.5 overflow-hidden rounded-full bg-muted" aria-hidden>
                      {counts.map(({ status, n }) => (
                        <div key={status} className={barColour[status]} style={{ width: `${(n / bids.length) * 100}%` }} />
                      ))}
                    </div>
                    <ul className="mt-4 divide-y">
                      {bids.map((b) => (
                        <li key={b.bid_id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                          <Link href={`${base}/tenders/${t.id}/bids/${b.bid_id}`} className="font-medium hover:underline">
                            {b.company}
                          </Link>
                          {b.bid_status === "under_evaluation" || b.bid_status === "submitted" ? (
                            <OverallBadge status={b.suggested} label={dict.overall[b.suggested]} />
                          ) : (
                            <BidStateBadge status={b.bid_status} label={dict.bidStatus[b.bid_status]} />
                          )}
                        </li>
                      ))}
                    </ul>
                  </div>

                  <Button asChild size="lg" className="w-full sm:w-auto">
                    <Link href={`${base}/tenders/${t.id}`}>
                      {o.tenders.open}
                      <ArrowRight className="size-5" aria-hidden />
                    </Link>
                  </Button>
                </CardContent>
              </Card>
            );
          })}
        </section>

        <div className="space-y-6">
          {/* Needs attention */}
          <section className="space-y-4">
            <h2 className="font-display text-2xl font-extrabold tracking-tight">{o.attention.title}</h2>
            {attention.length === 0 && <p className="text-muted-foreground">{o.attention.empty}</p>}
            {attention.map((item) => {
              const isPrice = item.kind === "lowBid";
              const text = isPrice
                ? fill(o.attention.lowBid, { name: item.bidder, pct: item.pctBelow })
                : fill(o.attention.decide, { name: item.bidder, n: item.checks });
              const Icon = isPrice ? TrendingDown : AlertTriangle;
              const href = isPrice
                ? `${base}/evaluations/${item.tenderId}`
                : `${base}/tenders/${item.tenderId}/bids/${item.bidId}`;
              return (
                <Card key={`${item.kind}-${item.bidId}`} className="gap-4 py-5">
                  <CardContent className="space-y-4 px-5">
                    <div className="flex gap-3">
                      <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-warning-soft text-warning">
                        <Icon className="size-5" aria-hidden />
                      </span>
                      <div>
                        <p className="font-mono text-xs text-muted-foreground">{item.reference}</p>
                        <p className="mt-0.5 text-[15px] leading-snug">{text}</p>
                      </div>
                    </div>
                    <Button asChild variant="outline" className="w-full">
                      <Link href={href}>
                        {isPrice ? o.attention.lowBidAction : o.attention.decideAction}
                      </Link>
                    </Button>
                  </CardContent>
                </Card>
              );
            })}
          </section>

          {/* Quick actions */}
          <section className="space-y-3">
            <h2 className="font-display text-2xl font-extrabold tracking-tight">{o.quickLinks}</h2>
            <Button asChild variant="outline" size="lg" className="w-full justify-start">
              <Link href={`${base}/drafts`}>
                <FilePenLine className="size-5" aria-hidden />
                {dict.nav.drafts}
              </Link>
            </Button>
            <Button asChild variant="outline" size="lg" className="w-full justify-start">
              <Link href={`${base}/tenders`}>
                <FolderOpen className="size-5" aria-hidden />
                {o.allTenders}
              </Link>
            </Button>
          </section>
        </div>
      </div>
    </div>
  );
}

function Fact({ Icon, label, value }: { Icon: typeof IndianRupee; label: string; value: string }) {
  return (
    <div>
      <dt className="flex items-center gap-1.5 text-xs text-muted-foreground">
        <Icon className="size-3.5 shrink-0" aria-hidden />
        {label}
      </dt>
      <dd className="figures mt-1 text-lg font-semibold">{value}</dd>
    </div>
  );
}
