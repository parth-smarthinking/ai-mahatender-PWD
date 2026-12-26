import Link from "next/link";

import type { Dictionary } from "@/i18n/dictionaries";
import { cn } from "@/lib/utils";

import type { Outcome, PricedBid } from "../server/tender";
import { Icon } from "./icon";

const colours: Record<Outcome, string> = { qualified: "pk-green", disqualified: "pk-red", clarification: "pk-amber", pending: "pk-grey" };

export function OutcomeChip({ outcome, dict }: { outcome: Outcome; dict: Dictionary }) {
  return <span className={cn("pk-chip pr-chip", colours[outcome])}>{dict.results.outcome[outcome]}</span>;
}

/** The bidders whose prices are not opened, each with the reason. */
export function NotRanked({ bids, base, dict }: { bids: PricedBid[]; base: string; dict: Dictionary }) {
  if (bids.length === 0) return null;
  const r = dict.results;
  return (
    <section aria-labelledby="not-ranked" className="flex flex-col gap-2.5">
      <div>
        <h2 id="not-ranked" className="text-[1.0625rem] font-extrabold">{r.notRanked}</h2>
        <p className="mt-1 text-[0.8125rem] text-muted-foreground">{r.notRankedHint}</p>
      </div>
      {bids.map((bid) => (
        <Link key={bid.id} href={`${base}/${bid.id}`} className="pk-card flex flex-wrap items-center gap-3 px-[1.125rem] py-3.5 sm:flex-nowrap">
          <OutcomeChip outcome={bid.outcome} dict={dict} />
          <b className="text-[0.875rem]">{bid.company}</b>
          <span className="min-w-0 flex-[1_1_12rem] text-[0.8125rem] text-muted-foreground">
            {[bid.outcome !== "disqualified" && r.notFinal, bid.reason].filter(Boolean).join(" ")}
          </span>
          <Icon name="next" size={1.125} className="text-[#8a877f]" />
        </Link>
      ))}
    </section>
  );
}
