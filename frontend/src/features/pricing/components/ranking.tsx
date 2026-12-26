import Link from "next/link";

import type { Dictionary } from "@/i18n/dictionaries";
import { fill, formatINR } from "@/lib/format";
import { cn } from "@/lib/utils";

import { moment, versus } from "../format";
import type { PriceRank, PriceState } from "../server/queries";
import type { PricedBid } from "../server/tender";
import { Icon } from "./icon";

type Ranking = NonNullable<PriceState["ranking"]>;

/** Four figures: the estimate, L1, how far apart the prices are, and how many bidders qualified. */
export function Tiles({ order, others, estimate, dict }: { order: PriceRank[]; others: PricedBid[]; estimate: number; dict: Dictionary }) {
  const t = dict.results.tiles;
  const first = order[0];
  const last = order[order.length - 1];
  const spread = Number(last.over_lowest);
  const left = others.filter((bid) => bid.outcome === "disqualified").length;
  const tiles = [
    { label: t.estimated, value: formatINR(estimate), text: t.estimatedFrom, colours: "bg-info-soft text-info" },
    {
      label: t.lowest,
      value: formatINR(Number(first.total)),
      text: `${order.filter((r) => r.rank === 1).map((r) => r.company).join(", ")} · ${versus(first.percent, dict)}`,
      colours: "bg-success-soft text-success",
    },
    {
      label: fill(t.spread, { last: `L${last.rank}` }),
      value: order.length > 1 ? formatINR(spread) : "–",
      text: order.length > 1 ? fill(t.spreadText, { pct: ((spread / Number(first.total)) * 100).toFixed(1) }) : t.onlyOne,
      colours: "bg-[#f6efdd] text-[#7a5a16]",
    },
    {
      label: t.qualified,
      value: String(order.length),
      text: others.length === 0 ? t.none : left === others.length ? fill(t.disqualified, { n: left }) : fill(t.others, { n: others.length }),
      colours: "bg-accent text-accent-foreground",
    },
  ];
  return (
    <dl className="grid grid-cols-1 gap-3 min-[26rem]:grid-cols-2 xl:grid-cols-4">
      {tiles.map((tile) => (
        <div key={tile.label} className={cn("pr-tile", tile.colours)}>
          <dt>{tile.label}</dt>
          <dd>{tile.value}</dd>
          <dd className="pr-tileText">{tile.text}</dd>
        </div>
      ))}
    </dl>
  );
}

const medal = (rank: number) => (rank === 1 ? "pr-medal-1" : rank === 2 ? "pr-medal-2" : "pr-medal-3");
const bar = (rank: number) => (rank === 1 ? "#1e7b45" : rank === 2 ? "#36557f" : "#8a877f");

/** L1, L2, ... each with its price as a bar beside the estimate. */
export function RankingList({ ranking, estimate, base, dict }: { ranking: Ranking; estimate: number; base: string; dict: Dictionary }) {
  const r = dict.results;
  const { order } = ranking;
  const most = Math.max(estimate, ...order.map((row) => Number(row.total)));
  const share = (amount: number) => `${(amount / most) * 100}%`;
  return (
    <section aria-labelledby="ranking" className="flex flex-col gap-3">
      <div>
        <h2 id="ranking" className="text-[1.25rem] font-extrabold">{r.ranking}</h2>
        <p className="mt-1 text-[0.84375rem] text-muted-foreground">{r.rankingHint}</p>
        <p className="mt-1 text-[0.78125rem] text-[#8a877f]">{fill(r.rankedBy, { name: ranking.by, when: moment(ranking.at) })}</p>
      </div>
      {ranking.stale && (
        <p role="alert" className="pk-note pk-note-warn">
          <Icon name="warning" /> <span>{dict.priceEval.stale}</span>
        </p>
      )}
      <ol className="flex flex-col gap-2.5">
        {order.map((row) => (
          <li key={row.bid_id}>
            <Link href={`${base}/${row.bid_id}`} className={cn("pk-card pr-rank", row.rank === 1 && "pr-first")}>
              <span className={cn("pr-medal", medal(row.rank))}>L{row.rank}</span>
              <span className="min-w-0 flex-[1_1_14rem]">
                <span className="flex flex-wrap items-center gap-2">
                  <b className="text-[1rem]">{row.company}</b>
                  {row.rank === 1 && !row.tie && (
                    <span className="pk-chip pr-chip pk-green">
                      <Icon name="check" size={0.75} /> {r.recommended}
                    </span>
                  )}
                  {row.tie && <span className="pk-chip pr-chip pk-amber">{r.tie}</span>}
                  {row.unusually_low && (
                    <span className="pk-chip pr-chip pk-amber">
                      <Icon name="warning" size={0.75} /> {r.unusuallyLow}
                    </span>
                  )}
                </span>
                <span className="block text-[0.78125rem] text-muted-foreground">{r.noCity}</span>
                <span className="pr-track" aria-hidden>
                  <span style={{ width: share(Number(row.total)), background: bar(row.rank) }} />
                  <i style={{ left: share(estimate) }} />
                </span>
              </span>
              <span className="min-w-[10.625rem] basis-full lg:basis-auto lg:text-right">
                <b className="block font-mono text-[1.125rem]">{formatINR(Number(row.total))}</b>
                <span className={cn("text-[0.78125rem]", row.unusually_low ? "text-warning" : "text-muted-foreground")}>
                  {versus(row.percent, dict, true)}
                  {Number(row.over_lowest) > 0 && ` · +${formatINR(Number(row.over_lowest))}`}
                </span>
              </span>
              <span className="pk-chip pr-chip pk-grey">{r.noAi}</span>
              <Icon name="next" size={1.125} className="ml-auto text-[#8a877f] lg:ml-0" />
            </Link>
            {row.unusually_low && (
              <p className="pk-note pk-note-warn mt-2">
                <Icon name="warning" /> <span>{fill(r.lowNote, { pct: Math.round(Math.abs(Number(row.percent))) })}</span>
              </p>
            )}
          </li>
        ))}
      </ol>
      <span className="flex items-center gap-1.5 text-[0.75rem] text-[#8a877f]">
        <span className="h-3 w-0.5 bg-foreground" aria-hidden />
        {fill(r.barNote, { amount: formatINR(estimate) })}
      </span>
    </section>
  );
}

/** The same bidders beside each other, one line per question. */
export function Comparison({ order, bids, base, dict }: { order: PriceRank[]; bids: PricedBid[]; base: string; dict: Dictionary }) {
  const r = dict.results;
  const checks = new Map(bids.map((bid) => [bid.id, bid.checks]));
  const missing = <span className="text-muted-foreground">{r.notAvailable}</span>; // the AI does not rate bidders yet
  const met = (id: string) => {
    const all = checks.get(id) ?? [];
    return fill(r.checksCount, { met: all.filter((c) => c.status === "met").length, total: all.length });
  };
  const rows: { label: string; className?: string; cell: (row: PriceRank) => React.ReactNode; tone?: (row: PriceRank) => string | false }[] = [
    { label: r.row.quoted, className: "font-mono font-bold", cell: (row) => formatINR(Number(row.total)) },
    { label: r.row.vsEstimate, cell: (row) => versus(row.percent, dict), tone: (row) => row.unusually_low && "text-warning" },
    { label: r.row.diffL1, className: "font-mono", cell: (row) => (Number(row.over_lowest) > 0 ? `+${formatINR(Number(row.over_lowest))}` : "—") },
    { label: r.row.checks, cell: (row) => met(row.bid_id) },
    { label: r.row.similarWork, cell: () => missing },
    { label: r.row.capacity, cell: () => missing },
    { label: r.row.price, cell: () => missing },
    { label: r.row.ai, cell: () => missing },
  ];
  return (
    <section aria-labelledby="compare" className="flex flex-col gap-3">
      <h2 id="compare" className="text-[1.25rem] font-extrabold">{r.compare}</h2>
      <div className="pk-card">
        <div className="overflow-x-auto">
          <table className="pr-compare" style={{ minWidth: `${8 + order.length * 11}rem` }}>
            <thead>
              <tr>
                <td />
                {order.map((row) => (
                  <th key={row.bid_id} scope="col">
                    <span className="block font-mono text-[0.6875rem] text-accent-foreground">{row.label}</span>
                    <Link href={`${base}/${row.bid_id}`} className="text-[0.84375rem] text-primary underline hover:text-accent-foreground">
                      {row.company}
                    </Link>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map(({ label, className, cell, tone }) => (
                <tr key={label}>
                  <th scope="row">{label}</th>
                  {order.map((row) => (
                    <td key={row.bid_id} className={cn(className, tone?.(row))}>
                      {cell(row)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
