import { notFound } from "next/navigation";

import { Icon } from "@/features/pricing/components/icon";
import { OutcomeChip } from "@/features/pricing/components/not-ranked";
import { PriceHeader } from "@/features/pricing/components/price-header";
import { versus } from "@/features/pricing/format";
import { against } from "@/features/pricing/items";
import { getPriceState, type PriceRank, type PriceState } from "@/features/pricing/server/queries";
import { getPricedTender, type CheckStatus, type PricedBid } from "@/features/pricing/server/tender";
import { getDictionary, getLocale, type Dictionary } from "@/i18n/dictionaries";
import { fill, formatINR } from "@/lib/format";
import { cn } from "@/lib/utils";

import "@/features/pricing/components/pricing.css";

type Props = PageProps<"/[lang]/officer/evaluations/[ref]/[bidder]">;

const colours: Record<CheckStatus, string> = { met: "pk-green", not_met: "pk-red", unclear: "pk-amber" };

export async function generateMetadata({ params }: Props) {
  const { ref, bidder } = await params;
  const data = await getPricedTender(ref);
  const name = data?.bids.find((b) => b.id === bidder)?.company;
  return { title: [name, data?.tender.reference].filter(Boolean).join(" · ") };
}

/** Why a bidder is where it is: its price against the others, and its document check. */
export default async function PriceBidderPage({ params }: Props) {
  const { ref, bidder } = await params;
  const data = await getPricedTender(ref);
  const bid = data?.bids.find((b) => b.id === bidder);
  if (!data || !bid) notFound(); // deleted, withdrawn, or of another office
  const [dict, locale, price] = await Promise.all([getDictionary(), getLocale(), getPriceState(ref)]);
  const r = dict.results;
  const { tender } = data;
  const order = price.ranking?.order ?? [];
  const row = order.find((o) => o.bid_id === bid.id);
  const met = bid.checks.filter((c) => c.status === "met").length;

  return (
    <div className="pr-page">
      <PriceHeader
        back={{ href: `/${locale}/officer/evaluations/${tender.id}`, label: tender.reference }}
        reference={tender.reference}
        chips={
          <>
            <OutcomeChip outcome={bid.outcome} dict={dict} />
            {row && <span className="pk-chip pr-chip pk-navy">{row.label}</span>}
          </>
        }
        title={bid.company}
        text={`${r.noCity} · ${tender.title}`}
      />

      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
        <div className="flex min-w-0 flex-col gap-5">
          <Position bid={bid} row={row} total={order.length} dict={dict} />
          <Assessment bid={bid} row={row} price={price} dict={dict} />
        </div>

        <section aria-labelledby="checks" className="pk-card px-[1.375rem] py-5">
          <div className="mb-1 flex flex-wrap items-center gap-2.5">
            <h2 id="checks" className="flex-1 text-[1.0625rem] font-extrabold">{r.checksTitle}</h2>
            {bid.checks.length > 0 && (
              <span className={cn("pk-chip h-[1.625rem] normal-case", met === bid.checks.length ? "pk-green" : "pk-amber")}>
                {fill(r.checksCount, { met, total: bid.checks.length })}
              </span>
            )}
          </div>
          {bid.checks.length === 0 && <p className="pt-3 text-[0.8125rem] text-muted-foreground">{r.noChecks}</p>}
          {bid.checks.map((check) => (
            <div key={check.code} className="pr-check">
              <div className="flex items-center gap-2.5">
                <b className="min-w-0 flex-1 text-[0.84375rem] font-semibold">
                  {check.code} · {check.title}
                </b>
                <span className={cn("pk-chip pr-chip", colours[check.status])}>{dict.criterionStatus[check.status]}</span>
              </div>
              <p className="text-[0.8125rem] text-muted-foreground">{check.reason}</p>
              {check.source && (
                <span className="flex items-center gap-1.5 text-[0.75rem] text-info [overflow-wrap:anywhere]">
                  <Icon name="paper" size={0.8125} /> {check.source.file} · {dict.common.page} {check.source.page}
                </span>
              )}
            </div>
          ))}
        </section>
      </div>
    </div>
  );
}

/** The rank with its three figures, or why there is none. */
function Position({ bid, row, total, dict }: { bid: PricedBid; row: PriceRank | undefined; total: number; dict: Dictionary }) {
  const r = dict.results;
  const facts = [
    { label: r.row.quoted, value: row && formatINR(Number(row.total)), colours: "bg-success-soft text-success" },
    {
      label: r.row.vsEstimate,
      value: row && versus(row.percent, dict),
      colours: row?.unusually_low ? "bg-warning-soft text-warning" : "bg-info-soft text-info",
    },
    { label: r.row.diffL1, value: row && (Number(row.over_lowest) > 0 ? `+${formatINR(Number(row.over_lowest))}` : "—"), colours: "bg-background text-[#4a4844]" },
  ];
  return (
    <section aria-labelledby="why" className="pk-card flex flex-col gap-3.5 px-[1.375rem] py-5">
      <h2 id="why" className="flex items-center gap-2.5 text-[1.0625rem] font-extrabold">
        <span className="pk-icon pr-iconSmall pk-icon-teal">
          <Icon name="rank" size={1.125} />
        </span>
        {r.why}
      </h2>
      <p className="text-[0.875rem]">
        {row
          ? fill(r.positionRanked, { rank: row.label, total })
          : bid.outcome === "qualified"
            ? r.positionSealed
            : [r.notRankedOne, bid.outcome !== "disqualified" && r.notFinal, bid.reason].filter(Boolean).join(" ")}
      </p>
      <dl className="grid gap-2.5 sm:grid-cols-3">
        {facts.map((fact) => (
          <div key={fact.label} className={cn("pr-fact", fact.colours)}>
            <dt>{fact.label}</dt>
            <dd>{fact.value ?? "–"}</dd>
          </div>
        ))}
      </dl>
      {row?.rank === 1 && !row.tie && (
        <p className="pk-note pk-note-info">
          <Icon name="info" /> <span>{r.decisionPending}</span>
        </p>
      )}
      {row?.tie && (
        <p className="pk-note pk-note-warn">
          <Icon name="warning" /> <span>{r.tie}</span>
        </p>
      )}
    </section>
  );
}

/** The place of the AI assessment. There is none yet, and the card says so; the price check
 *  shows what the priced BOQ itself tells. */
function Assessment({ bid, row, price, dict }: { bid: PricedBid; row: PriceRank | undefined; price: PriceState; dict: Dictionary }) {
  const r = dict.results;
  const percent = Math.abs(Number(row?.percent ?? 0)).toFixed(1);
  const rates = price.bidders.find((b) => b.bid_id === bid.id)?.rates ?? [];
  const items = price.items
    .map((item, i) => ({ sl: item.sl, percent: against(rates[i] ?? null, item.estimated_rate) }))
    .filter((item): item is { sl: string; percent: number } => item.percent !== null && Math.round(item.percent) < 0)
    .sort((a, b) => a.percent - b.percent);
  const facts = row && [
    row.percent !== null && fill(Number(row.percent) <= 0 ? r.priceBelow : r.priceAbove, { pct: percent }),
    items[0] && fill(r.lowestItem, { n: items[0].sl, pct: Math.round(-items[0].percent) }),
  ];
  const lines = [
    { label: r.row.similarWork, text: r.aiMissing },
    { label: r.row.capacity, text: r.aiMissing },
    { label: r.row.price, text: facts ? facts.filter(Boolean).join(" ") : r.aiMissing },
  ];
  return (
    <section aria-labelledby="ai" className="pk-card flex flex-col gap-2.5 border-[#ddd7f3] bg-[linear-gradient(170deg,#f3f1fb_0%,#f7f6f3_40%)] px-[1.375rem] py-5">
      <div className="flex flex-wrap items-center gap-2.5">
        <h2 id="ai" className="flex flex-1 items-center gap-2.5 text-[1.0625rem] font-extrabold">
          <span className="pk-icon pr-iconSmall pk-icon-violet">
            <Icon name="spark" size={1.125} />
          </span>
          {r.aiTitle}
        </h2>
        <span className="pk-chip h-[1.625rem] pk-grey">{r.notAvailable}</span>
      </div>
      <p className="text-[0.8125rem] leading-[1.5] text-muted-foreground">{r.aiHint}</p>
      <div>
        {lines.map((line) => (
          <div key={line.label} className="pr-note">
            <b>{line.label}</b>
            <span className="pk-dot">
              <i className="bg-[#bdbab3]" />–
            </span>
            <span>{line.text}</span>
          </div>
        ))}
      </div>
      <div className="rounded-[0.75rem] border border-warning-line bg-[#fff8ea] px-3.5 py-3 text-[0.8125rem] text-[#6e4500]">
        <b>{r.concerns}</b>
        <ul className="mt-1.5 list-disc pl-[1.125rem] leading-[1.6]">
          <li>{row?.unusually_low ? fill(r.lowNote, { pct: Math.round(Number(percent)) }) : r.noConcerns}</li>
        </ul>
      </div>
    </section>
  );
}
