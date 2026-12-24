import { CircleAlert, CircleCheck, CircleX } from "lucide-react";

import type { Locale } from "@/i18n/config";
import type { ReportsOverview } from "@/lib/data";
import { fill, formatINR, tr } from "@/lib/format";
import { cn } from "@/lib/utils";

/*
  Charts for the Reports page, drawn with plain HTML (no chart library): server-rendered,
  printable, readable without colour (legends, icons, labels) and with a hover tooltip on
  every mark (the title attribute).

  Chart colours are lighter steps of the theme's navy / maroon / teal, checked with the
  dataviz palette validator (lightness, chroma, colour-blind separation, contrast) on both
  the light and the dark surface. Outcome colours are the app's status colours, always
  with an icon and a word.
*/
export const CHART = { navy: "#4572b8", maroon: "#b8405a", teal: "#14a096" } as const;

const OUTCOMES = [
  { key: "qualified", bar: "bg-success", text: "text-success", Icon: CircleCheck },
  { key: "clarification", bar: "bg-warning", text: "text-warning", Icon: CircleAlert },
  { key: "disqualified", bar: "bg-danger", text: "text-danger", Icon: CircleX },
] as const;

/** 100% bars: per tender, how many bidders qualified / need clarification / were disqualified. */
export function OutcomeBars({
  rows,
  labels,
}: {
  rows: ReportsOverview["outcomes"];
  labels: Record<(typeof OUTCOMES)[number]["key"], string>;
}) {
  return (
    <div className="space-y-4">
      <ul className="flex flex-wrap gap-x-4 gap-y-1.5 text-sm" aria-label="Legend">
        {OUTCOMES.map(({ key, text, Icon }) => (
          <li key={key} className="inline-flex items-center gap-1.5 text-muted-foreground">
            <Icon className={cn("size-4", text)} aria-hidden />
            {labels[key]}
          </li>
        ))}
      </ul>
      <ul className="space-y-3.5">
        {rows.map((row) => {
          const total = row.qualified + row.clarification + row.disqualified;
          return (
            <li key={row.id} className="space-y-1.5">
              <p className="flex items-baseline justify-between gap-3 text-sm">
                <span className="truncate font-medium" title={row.title}>
                  <span className="figures mr-1.5 font-mono text-xs text-muted-foreground">{row.id}</span>
                  {row.title}
                </span>
                <span className="figures shrink-0 text-muted-foreground">{total}</span>
              </p>
              <div className="flex h-7 gap-[2px] overflow-hidden rounded-lg">
                {OUTCOMES.filter(({ key }) => row[key] > 0).map(({ key, bar }) => (
                  <div
                    key={key}
                    title={`${labels[key]}: ${row[key]}`}
                    style={{ flexGrow: row[key] }}
                    className={cn("grid min-w-7 place-items-center text-xs font-bold text-white transition-opacity hover:opacity-85", bar)}
                  >
                    {row[key]}
                  </div>
                ))}
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/** Horizontal bars: which requirements are not met or unclear. One hue (navy). */
export function ReasonBars({
  rows,
  countLabel,
  locale,
}: {
  rows: ReportsOverview["reasons"];
  countLabel: string;
  locale: Locale;
}) {
  const max = Math.max(1, ...rows.map((r) => r.count));
  return (
    <ul className="space-y-3">
      {rows.map((row) => {
        const name = tr(row.title, locale);
        const text = fill(countLabel, { n: row.count });
        return (
          <li key={row.title.en} className="grid grid-cols-[minmax(0,9.5rem)_1fr] items-center gap-3 text-sm sm:grid-cols-[minmax(0,12rem)_1fr]">
            <span className="line-clamp-2 text-muted-foreground" title={name}>
              {name}
            </span>
            <span className="flex items-center gap-2" title={`${name}: ${text}`}>
              <span
                className="h-5 rounded-r-[4px] transition-opacity hover:opacity-85"
                style={{ width: `${(row.count / max) * 82}%`, background: CHART.navy }}
              />
              <span className="figures shrink-0 font-semibold">{row.count}</span>
            </span>
          </li>
        );
      })}
    </ul>
  );
}

/**
 * Dot strip: each qualified bidder's price as % of the estimate, one row per tender. The
 * estimate is the 0 line; the "unusually low" limit is a dashed line. L1 is maroon and
 * labelled; the others are navy. A table view is available below.
 */
export function PriceStrip({
  rows,
  lowPct,
  labels,
  words,
}: {
  rows: ReportsOverview["spreads"];
  lowPct: number;
  labels: { estimate: string; low: string; l1: string; other: string; sealed: string; table: string; bidder: string; quoted: string; vsEstimate: string };
  words: { below: string; above: string };
}) {
  const all = rows.flatMap((r) => r.bidders.map((b) => b.pct));
  const min = Math.min(-lowPct - 5, Math.floor(Math.min(0, ...all) / 5) * 5);
  const max = Math.max(5, Math.ceil(Math.max(0, ...all) / 5) * 5);
  const x = (pct: number) => ((pct - min) / (max - min)) * 100;
  const ticks: number[] = [];
  for (let t = min; t <= max; t += 5) ticks.push(t);
  const vs = (pct: number) => fill(pct <= 0 ? words.below : words.above, { pct: Math.abs(pct).toFixed(1) });

  return (
    <div className="space-y-4">
      <ul className="flex flex-wrap gap-x-5 gap-y-1.5 text-sm text-muted-foreground" aria-label="Legend">
        <li className="inline-flex items-center gap-2">
          <span className="size-3.5 rounded-full ring-2 ring-card" style={{ background: CHART.maroon }} aria-hidden />
          {labels.l1}
        </li>
        <li className="inline-flex items-center gap-2">
          <span className="size-3 rounded-full" style={{ background: CHART.navy }} aria-hidden />
          {labels.other}
        </li>
        <li className="inline-flex items-center gap-2">
          <span className="h-3.5 w-0 border-l-2 border-dashed border-muted-foreground/60" aria-hidden />
          {labels.low} (−{lowPct}%)
        </li>
      </ul>

      <div className="grid grid-cols-[minmax(0,7.5rem)_1fr] gap-x-3 sm:grid-cols-[minmax(0,9rem)_1fr]">
        {rows.map((row) => (
          <div key={row.id} className="contents">
            <p className="flex h-12 items-center truncate font-mono text-xs text-muted-foreground" title={row.title}>
              {row.id}
            </p>
            <div className="relative h-12 border-b border-border/70">
              {/* estimate and the "unusually low" limit */}
              <span className="absolute inset-y-0 w-0 border-l-2 border-foreground/35" style={{ left: `${x(0)}%` }} aria-hidden />
              <span className="absolute inset-y-0 w-0 border-l-2 border-dashed border-muted-foreground/50" style={{ left: `${x(-lowPct)}%` }} aria-hidden />
              {row.bidders.length === 0 ? (
                <span className="absolute inset-y-0 left-2 flex items-center text-sm text-muted-foreground italic">{labels.sealed}</span>
              ) : (
                row.bidders.map((b) => (
                  <span
                    key={b.code}
                    title={`${b.l1 ? "L1 · " : ""}${b.name}: ${formatINR(b.quoted)} (${vs(b.pct)})`}
                    className={cn(
                      "absolute top-1/2 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2 ring-card transition-transform hover:scale-125",
                      b.l1 ? "z-10 size-4" : "size-3",
                    )}
                    style={{ left: `${x(b.pct)}%`, background: b.l1 ? CHART.maroon : CHART.navy }}
                  >
                    {b.l1 && (
                      <span className="absolute top-full left-1/2 mt-0.5 -translate-x-1/2 text-[11px] font-bold whitespace-nowrap text-foreground">
                        L1 {b.pct > 0 ? "+" : ""}{b.pct.toFixed(1)}%
                      </span>
                    )}
                  </span>
                ))
              )}
            </div>
          </div>
        ))}

        {/* x axis */}
        <span />
        <div className="relative h-6 text-[11px] text-muted-foreground">
          {ticks.map((t) => (
            <span key={t} className="figures absolute top-1 -translate-x-1/2" style={{ left: `${x(t)}%` }}>
              {t === 0 ? labels.estimate : `${t > 0 ? "+" : ""}${t}%`}
            </span>
          ))}
        </div>
      </div>

      <details className="text-sm">
        <summary className="cursor-pointer font-medium text-muted-foreground hover:text-foreground">{labels.table}</summary>
        <div className="mt-2 overflow-x-auto">
          <table className="w-full min-w-[28rem] text-left">
            <thead>
              <tr className="border-b text-muted-foreground">
                <th className="py-2 pr-3 font-medium" />
                <th className="py-2 pr-3 font-medium">{labels.bidder}</th>
                <th className="py-2 pr-3 font-medium">{labels.quoted}</th>
                <th className="py-2 font-medium">{labels.vsEstimate}</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {rows.flatMap((row) =>
                row.bidders.map((b) => (
                  <tr key={`${row.id}-${b.code}`}>
                    <td className="py-1.5 pr-3 font-mono text-xs text-muted-foreground">{row.id}</td>
                    <td className="py-1.5 pr-3">{b.l1 ? <strong>L1 · {b.name}</strong> : b.name}</td>
                    <td className="figures py-1.5 pr-3">{formatINR(b.quoted)}</td>
                    <td className="py-1.5">{vs(b.pct)}</td>
                  </tr>
                )),
              )}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  );
}
