import Link from "next/link";
import type { ReactNode } from "react";

import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries";
import type { ApiBidStatus } from "@/lib/evaluation-api";
import { formatDay } from "@/lib/format";
import type { BidView, TenderView } from "@/lib/tenders-api";
import { cn } from "@/lib/utils";

export type Step = "upload" | "checklist" | "signatures" | "results";
const STEPS: Step[] = ["upload", "checklist", "signatures", "results"];

const COLOUR: Record<ApiBidStatus, string> = {
  submitted: "rg-grey",
  under_evaluation: "rg-amber",
  qualified: "rg-green",
  disqualified: "rg-red",
  clarification_requested: "rg-amber",
  shortfall: "rg-amber",
  withdrawn: "rg-grey",
};

/**
 * The head of every page of one bidder: where it is, who it is, its state, the two actions
 * about the whole bid, and the four steps. A step that can't be opened yet is no link.
 */
export function BidHeader({
  dict,
  locale,
  tender,
  bid,
  status,
  again = false,
  steps,
  current,
  actions,
}: {
  dict: Dictionary;
  locale: Locale;
  tender: TenderView;
  bid: BidView;
  status: ApiBidStatus;
  again?: boolean; // final, but the files or the checklist changed since
  steps?: Record<Step, { href?: string; done: boolean }>; // none: a tender evaluated the old way
  current?: Step;
  actions?: ReactNode;
}) {
  const h = dict.bidPage.header;
  const base = `/${locale}/officer/tenders`;
  const facts: [string, string | null, boolean][] = [
    [h.officialId, bid.officialBidId, true],
    ["PAN", bid.pan, true],
    ["GSTIN", bid.gstin, true],
    [h.submitted, bid.submittedAt && formatDay(bid.submittedAt), false],
  ];
  return (
    <header className="bd bd-header rg-wide">
      <nav aria-label={h.where} className="bd-crumbs print:hidden">
        <Link href={base} className="rg-link">{h.evaluation}</Link>
        <span aria-hidden>›</span>
        <Link href={`${base}/${tender.id}`} className="rg-link">{tender.reference}</Link>
        <span aria-hidden>›</span>
        <span aria-current="page">{bid.company}</span>
      </nav>
      <div className="bd-firm">
        <div>
          <div className="bd-name">
            <h1>{bid.company}</h1>
            <span className={cn("bd-status", again ? "rg-amber" : COLOUR[status])}>{again ? dict.flow.bidState.again : dict.bidStatus[status]}</span>
          </div>
          <div className="bd-facts">
            {facts.map(([name, value, mono]) => (
              <span key={name}>
                {name} <b className={mono ? "bd-mono" : undefined}>{value ?? "–"}</b>
              </span>
            ))}
          </div>
        </div>
        {actions}
      </div>
      {steps && (
        <nav aria-label={h.steps}>
          <ol className="bd-steps">
            {STEPS.map((step, i) => {
              const { href, done } = steps[step];
              const state = step === current ? "now" : done ? "done" : "todo";
              const inside = (
                <>
                  <i aria-hidden>{state === "done" ? "✓" : i + 1}</i>
                  <span>
                    <b>{dict.flow.steps[step]}</b>
                    <span>{h.notes[step]}</span>
                  </span>
                </>
              );
              return (
                <li key={step}>
                  {href ? (
                    <Link href={href} aria-current={state === "now" ? "step" : undefined} className="bd-step" data-state={state}>{inside}</Link>
                  ) : (
                    <span aria-current={state === "now" ? "step" : undefined} className="bd-step" data-state={state}>{inside}</span>
                  )}
                </li>
              );
            })}
          </ol>
        </nav>
      )}
    </header>
  );
}
