import { notFound } from "next/navigation";

import { Icon } from "@/features/pricing/components/icon";
import { OutcomeChip } from "@/features/pricing/components/not-ranked";
import { PriceHeader } from "@/features/pricing/components/price-header";
import { versus } from "@/features/pricing/format";
import { against } from "@/features/pricing/items";
import { getPriceState, type PriceRank, type PriceState } from "@/features/pricing/server/queries";
import { getPricedTender, type PricedBid } from "@/features/pricing/server/tender";
import { getDictionary, getLocale, type Dictionary } from "@/i18n/dictionaries";
import { fill, formatINR } from "@/lib/format";
import { cn } from "@/lib/utils";

import "@/features/pricing/components/pricing.css";

type Props = PageProps<"/[lang]/officer/evaluations/[ref]/[bidder]">;

export async function generateMetadata({ params }: Props) {
  const { ref, bidder } = await params;
  const data = await getPricedTender(ref);
  const name = data?.bids.find((b) => b.id === bidder)?.company;
  return { title: [name, data?.tender.reference].filter(Boolean).join(" · ") };
}

/** Why a bidder is where it is: its price against the others and the estimate. */
export default async function PriceBidderPage({ params }: Props) {
  const { ref, bidder } = await params;
  const data = await getPricedTender(ref);
  const bid = data?.bids.find((b) => b.id === bidder);
  if (!data || !bid) notFound(); // deleted, withdrawn, or of another office
  const [dict, locale, price] = await Promise.all([getDictionary(), getLocale(), getPriceState(ref)]);
  const { tender } = data;
  const order = price.ranking?.order ?? [];
  const row = order.find((o) => o.bid_id === bid.id);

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
        text={tender.title}
      />

      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
        <Position bid={bid} row={row} total={order.length} dict={dict} />
        {row && <PriceCheck bid={bid} row={row} price={price} dict={dict} />}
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

/** What the priced BOQ itself tells: the price and the lowest rate against the estimate. */
function PriceCheck({ bid, row, price, dict }: { bid: PricedBid; row: PriceRank; price: PriceState; dict: Dictionary }) {
  const r = dict.results;
  const percent = Math.abs(Number(row.percent ?? 0));
  const rates = price.bidders.find((b) => b.bid_id === bid.id)?.rates ?? [];
  const [lowest] = price.items
    .map((item, i) => ({ sl: item.sl, percent: against(rates[i] ?? null, item.estimated_rate) }))
    .filter((item): item is { sl: string; percent: number } => item.percent !== null && Math.round(item.percent) < 0)
    .sort((a, b) => a.percent - b.percent);
  const facts = [
    row.percent !== null && fill(Number(row.percent) <= 0 ? r.priceBelow : r.priceAbove, { pct: percent.toFixed(1) }),
    lowest && fill(r.lowestItem, { n: lowest.sl, pct: Math.round(-lowest.percent) }),
  ].filter(Boolean);
  if (facts.length === 0) return null; // the tender has no estimate to compare with
  return (
    <section aria-labelledby="price-check" className="pk-card flex flex-col gap-3.5 px-[1.375rem] py-5">
      <h2 id="price-check" className="flex items-center gap-2.5 text-[1.0625rem] font-extrabold">
        <span className="pk-icon pr-iconSmall pk-icon-gold">
          <Icon name="rupee" size={1.125} />
        </span>
        {r.row.price}
      </h2>
      <ul className="list-disc pl-[1.125rem] text-[0.875rem] leading-[1.6]">
        {facts.map((fact) => (
          <li key={String(fact)}>{fact}</li>
        ))}
      </ul>
      {row.unusually_low && (
        <p className="pk-note pk-note-warn">
          <Icon name="warning" /> <span>{fill(r.lowNote, { pct: Math.round(percent) })}</span>
        </p>
      )}
    </section>
  );
}
