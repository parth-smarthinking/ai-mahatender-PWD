import Link from "next/link";
import type { ReactNode } from "react";

import { IdTag } from "@/components/page-header";
import type { Dictionary } from "@/i18n/dictionaries";
import { fill, formatINR } from "@/lib/format";
import type { TenderView } from "@/lib/tenders-api";
import { cn } from "@/lib/utils";

import type { PriceStage } from "../server/queries";
import { Icon } from "./icon";

const colours: Record<PriceStage, string> = { technical: "pk-grey", prices: "pk-navy", awarded: "pk-green" };

export function StageChip({ stage, dict, icon }: { stage: PriceStage; dict: Dictionary; icon?: boolean }) {
  return (
    <span className={cn("pk-chip pr-chip", colours[stage])}>
      {icon && <Icon name="papers" size={0.75} />}
      {dict.results.stage[stage]}
    </span>
  );
}

/** The round arrow back, the reference with its chips, the name, a line about it, and the actions. */
export function PriceHeader({
  back,
  reference,
  chips,
  title,
  text,
  actions,
}: {
  back: { href: string; label: string };
  reference: string;
  chips: ReactNode;
  title: string;
  text: string;
  actions?: ReactNode;
}) {
  return (
    <div className="pk-title">
      <div className="min-w-0 flex-[1_1_28.75rem]">
        <div className="flex flex-wrap items-center gap-3">
          <Link href={back.href} aria-label={back.label} title={back.label} className="pk-back">
            <Icon name="back" />
          </Link>
          <span className="pk-line" aria-hidden />
          <IdTag>{reference}</IdTag>
          {chips}
        </div>
        <h1 className="mt-3">{title}</h1>
        <p>{text}</p>
      </div>
      {actions && <div className="flex flex-wrap gap-2.5 self-start sm:justify-end">{actions}</div>}
    </div>
  );
}

/** "Estimate ₹28,40,000 · Mumbai · 4 bidders" */
export function tenderLine(tender: TenderView, bidders: number, dict: Dictionary): string {
  const r = dict.results;
  return [
    fill(r.estimate, { amount: formatINR(tender.estimatedCost) }),
    tender.region ? dict.regions[tender.region] : dict.tenderFilters.notSet,
    bidders === 1 ? r.bidder : fill(r.bidders, { n: bidders }),
  ].join(" · ");
}

const ORDER = ["technical", "upload", "rank", "statement", "decision"] as const;
export type Step = (typeof ORDER)[number];

/** The way from the technical result to the officer's decision. `now` is the step to do next. */
export function Steps({ now, dict }: { now: Step; dict: Dictionary }) {
  const r = dict.results;
  const at = ORDER.indexOf(now);
  return (
    <ol className="pk-card pk-steps" aria-label={r.stepsLabel}>
      {ORDER.map((step, i) => {
        const state = i < at ? "done" : i === at ? "now" : "later";
        return (
          <li key={step} className="contents">
            <span className="pk-step" data-state={state} aria-current={state === "now" ? "step" : undefined}
              title={step === "decision" ? r.decisionMissing : undefined}>
              <i>{state === "done" ? <Icon name="check" size={0.8125} /> : i + 1}</i>
              {r.steps[step]}
            </span>
            {i < ORDER.length - 1 && <span className="pk-stepLine" data-state={state === "done" ? "done" : undefined} aria-hidden />}
          </li>
        );
      })}
    </ol>
  );
}
