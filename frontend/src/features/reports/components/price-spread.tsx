"use client";

import { useState } from "react";

import { Icon } from "@/features/pricing/components/icon";
import { cn } from "@/lib/utils";

export interface SpreadRow {
  reference: string;
  low: number | null; // percent: a price further below the estimate is unusually low
  bidders: { company: string; label: string; first: boolean; low: boolean; percent: number; amount: string; versus: string }[]; // none: sealed
}

export interface SpreadLabels {
  title: string;
  hint: string;
  table: string;
  chart: string;
  sealed: string;
  estimate: string;
  l1: string;
  other: string;
  low: string;
  empty: string;
  tender: string;
  bidder: string;
  quoted: string;
  vsEstimate: string;
}

const GREEN = "#1e7b45";
const NAVY = "#36557f";
const AMBER = "#c98a12";

/** The scale: from 20% below the estimate to 10% above it, or as far as the prices go. */
function scaleOf(rows: SpreadRow[]) {
  const all = rows.flatMap((row) => row.bidders.map((b) => b.percent));
  const from = Math.max(-100, Math.min(-20, Math.floor(Math.min(...all, 0) / 10) * 10));
  const to = Math.min(200, Math.max(10, Math.ceil(Math.max(...all, 0) / 10) * 10));
  const step = Math.ceil((to - from) / 100) * 10;
  const start = Math.floor(from / step) * step; // so that the estimate is one of the marks
  const end = Math.ceil(to / step) * step;
  const marks = Array.from({ length: (end - start) / step + 1 }, (_, i) => start + i * step);
  const place = (percent: number) => `${(Math.min(Math.max(percent, start), end) - start) / (end - start) * 100}%`;
  return { marks, place };
}

/** Each qualified bidder's price as a dot beside the estimate, one line per tender; or the same as a table. */
export function PriceSpread({ rows, labels }: { rows: SpreadRow[]; labels: SpreadLabels }) {
  const [table, setTable] = useState(false);
  const { marks, place } = scaleOf(rows);
  const priced = rows.filter((row) => row.bidders.length > 0);
  return (
    <section aria-labelledby="spread" className="pk-card rp-chart">
      <div className="flex flex-wrap items-start gap-3">
        <div className="min-w-0 flex-[1_1_16rem]">
          <h2 id="spread">{labels.title}</h2>
          <p>{labels.hint}</p>
        </div>
        {priced.length > 0 && (
          <button suppressHydrationWarning type="button" onClick={() => setTable(!table)} className="cursor-pointer text-[0.8125rem] font-semibold text-primary underline hover:text-accent-foreground">
            {table ? labels.chart : labels.table}
          </button>
        )}
      </div>

      {rows.length === 0 ? (
        <span className="text-[0.8125rem] text-muted-foreground">{labels.empty}</span>
      ) : table ? (
        <div className="overflow-x-auto rounded-[0.875rem] border">
          <table className="pk-table min-w-[36rem]">
            <thead>
              <tr>
                <th scope="col">{labels.tender}</th>
                <th scope="col">{labels.bidder}</th>
                <th scope="col" className="text-right">{labels.quoted}</th>
                <th scope="col" className="text-right">{labels.vsEstimate}</th>
              </tr>
            </thead>
            <tbody>
              {priced.flatMap((row) =>
                row.bidders.map((b, i) => (
                  <tr key={`${row.reference}-${i}`}>
                    <td className="font-mono">{row.reference}</td>
                    <td>{b.label} · {b.company}</td>
                    <td className="text-right font-mono">{b.amount}</td>
                    <td className={cn("text-right", b.low && "text-warning")}>{b.versus}</td>
                  </tr>
                )),
              )}
            </tbody>
          </table>
        </div>
      ) : (
        <>
          <div className="flex flex-col gap-3">
            {rows.map((row) => (
              <div key={row.reference} className="rp-spread">
                <span className="truncate font-mono" title={row.reference}>{row.reference}</span>
                {row.bidders.length === 0 ? (
                  <div className="rp-axis bg-muted">
                    <span className="absolute inset-0 flex items-center justify-center gap-1.5 text-[0.75rem] text-muted-foreground">
                      <Icon name="lock" size={0.8125} /> {labels.sealed}
                    </span>
                  </div>
                ) : (
                  <div className="rp-axis" style={{ background: row.low === null ? "#eef2ee" : `linear-gradient(90deg, #fff3dc 0 ${place(-row.low)}, #eef2ee ${place(-row.low)} 100%)` }}>
                    <span className="rp-estimate" style={{ left: place(0) }} />
                    <ul>
                      {row.bidders.map((b, i) => (
                        <li key={i} title={`${b.label} · ${b.company}: ${b.amount} (${b.versus})`}
                          style={{ left: place(b.percent), background: b.low ? AMBER : b.first ? GREEN : NAVY, zIndex: b.first ? 1 : undefined }}>
                          <span className="sr-only">{`${b.label}, ${b.company}: ${b.amount}, ${b.versus}`}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            ))}
          </div>
          <div className="rp-spread text-[0.71875rem] text-[#8a877f]" aria-hidden>
            <span />
            <span className="flex justify-between">
              {marks.map((mark) => (
                <span key={mark}>{mark === 0 ? labels.estimate : `${mark < 0 ? "−" : "+"}${Math.abs(mark)}%`}</span>
              ))}
            </span>
          </div>
          <div className="rp-legend">
            <span><i className="rounded-full" style={{ background: GREEN }} />{labels.l1}</span>
            <span><i className="rounded-full" style={{ background: NAVY }} />{labels.other}</span>
            <span><i className="rounded-full" style={{ background: AMBER }} />{labels.low}</span>
            <span><i className="w-0.5" style={{ background: "#1e1e1c" }} />{labels.estimate}</span>
          </div>
        </>
      )}
    </section>
  );
}
