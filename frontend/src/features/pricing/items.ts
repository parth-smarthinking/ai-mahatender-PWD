import { formatAmount } from "@/lib/format";

import type { ItemRow } from "./components/item-table";
import { plain } from "./format";
import type { PriceState } from "./server/queries";

const LONG = 90;

/** A BOQ item can be a whole paragraph: its beginning is enough to know it. */
function cut(text: string): string {
  if (text.length <= LONG) return text;
  const part = text.slice(0, LONG);
  return `${part.slice(0, part.lastIndexOf(" ") > LONG / 2 ? part.lastIndexOf(" ") : LONG)}…`;
}

/** A rate against the estimated one, in percent: -18.3 = 18.3% below. */
export function against(rate: string | null, estimate: string | null): number | null {
  return rate === null || !estimate || Number(estimate) <= 0 ? null : (Number(rate) / Number(estimate) - 1) * 100;
}

const signed = (percent: number) => {
  const whole = Math.round(percent);
  return `${whole < 0 ? "−" : whole > 0 ? "+" : ""}${Math.abs(whole)}%`;
};

/** The items that have a quantity (the others are headings), with the rates of these bidders. */
export function itemRows(price: PriceState, bidIds: string[]): ItemRow[] {
  const rates = bidIds.map((id) => price.bidders.find((b) => b.bid_id === id)?.rates ?? []);
  const limit = price.low_percent === null ? null : Number(price.low_percent);
  return price.items.flatMap((item, i) => {
    if (item.qty === null) return [];
    return [{
      sl: item.sl,
      text: cut(item.description),
      full: item.description,
      unit: item.unit,
      qty: plain(item.qty),
      estimate: item.estimated_rate === null ? "–" : plain(item.estimated_rate),
      rates: rates.map((list) => {
        const rate = list[i] ?? null;
        const percent = against(rate, item.estimated_rate);
        return {
          value: rate === null ? "–" : plain(rate),
          percent: percent === null ? null : signed(percent),
          low: percent !== null && limit !== null && percent < -limit,
        };
      }),
    }];
  });
}

/** The estimate's total, then each bidder's. */
export function itemTotals(price: PriceState, bidIds: string[]): string[] {
  const totals = bidIds.map((id) => price.bidders.find((b) => b.bid_id === id)?.total ?? null);
  return [price.estimated_total, ...totals].map((total) => (total === null ? "–" : formatAmount(Number(total))));
}
