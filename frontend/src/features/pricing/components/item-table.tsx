"use client";

import { useState } from "react";

import { cn } from "@/lib/utils";

const FEW = 5;

export interface ItemRow {
  sl: string;
  text: string; // cut to about a line
  full: string;
  unit: string;
  qty: string;
  estimate: string;
  rates: { value: string; percent: string | null; low: boolean }[];
}

export interface ItemTableLabels {
  title: string;
  showAll: string;
  showFew: string;
  item: string;
  qty: string;
  estimated: string;
  total: string;
}

/** Every bidder's rate for every item of the BOQ. It begins with the first few: the line at
 *  the end of the heading ("5 of 64 items") shows the rest. */
export function ItemTable({
  rows,
  bidders,
  totals,
  counts,
  labels,
}: {
  rows: ItemRow[];
  bidders: string[];
  totals: string[]; // the estimate's, then each bidder's
  counts: { few: string; all: string };
  labels: ItemTableLabels;
}) {
  const [all, setAll] = useState(false);
  const cut = rows.length > FEW;
  const count = all || !cut ? counts.all : counts.few;
  return (
    <section aria-labelledby="items" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-baseline gap-2.5">
        <h2 id="items" className="flex-1 text-[1.25rem] font-extrabold whitespace-nowrap">{labels.title}</h2>
        {cut ? (
          <button suppressHydrationWarning type="button" aria-expanded={all} onClick={() => setAll(!all)} title={all ? labels.showFew : labels.showAll}
            className="cursor-pointer text-[0.78125rem] text-muted-foreground hover:text-accent-foreground hover:underline">
            {count}
          </button>
        ) : (
          <span className="text-[0.78125rem] text-muted-foreground">{count}</span>
        )}
      </div>
      <div className="pk-card">
        <div className="overflow-x-auto">
          <table className="pk-table pr-items" style={{ minWidth: `${28 + bidders.length * 7}rem` }}>
            <thead>
              <tr>
                <th scope="col" className="w-16">#</th>
                <th scope="col">{labels.item}</th>
                <th scope="col">{labels.qty}</th>
                <th scope="col">{labels.estimated}</th>
                {bidders.map((name, i) => (
                  <th key={i} scope="col">{name}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {(all ? rows : rows.slice(0, FEW)).map((row, i) => (
                <tr key={i}>
                  <td>{row.sl}</td>
                  <td title={row.full === row.text ? undefined : row.full}>
                    {row.text} {row.unit && <span className="text-[#8a877f]">({row.unit})</span>}
                  </td>
                  <td className="font-mono">{row.qty}</td>
                  <td className="font-mono">{row.estimate}</td>
                  {row.rates.map((rate, j) => (
                    <td key={j} className={cn("font-mono", rate.low && "text-warning")}>
                      {rate.value}
                      {rate.percent && <span className={cn("block text-[0.71875rem]", !rate.low && "text-muted-foreground")}>{rate.percent}</span>}
                    </td>
                  ))}
                </tr>
              ))}
              <tr className="bg-muted">
                <td />
                <td><b>{labels.total}</b></td>
                <td />
                {totals.map((total, i) => (
                  <td key={i} className="font-mono"><b>{total}</b></td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
