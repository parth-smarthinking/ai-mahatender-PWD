import { TriangleAlert } from "lucide-react";
import Link from "next/link";

import { BidStateBadge, OverallBadge, resultTone } from "@/components/status-badge";
import type { BidEvaluation, Overall, ResultStatus } from "@/lib/evaluation-api";
import { fill } from "@/lib/format";
import { cn } from "@/lib/utils";

const cellColour: Record<ResultStatus, string> = {
  MET: "bg-success-soft text-success",
  NOT_MET: "bg-danger-soft text-danger",
  UNCLEAR: "bg-warning-soft text-warning",
  NOT_APPLICABLE: "bg-muted text-muted-foreground",
};

/**
 * Bids × criteria. Each cell is the current answer (the officer's if given, else the
 * system's) and links to that criterion on the bid's page, where the officer decides.
 * A server component: no state here, every decision is saved in the backend.
 */
export function LiveMatrix({
  bids,
  codes,
  titles,
  bidHref,
  labels,
}: {
  bids: BidEvaluation[];
  codes: string[];
  titles: Record<string, string>;
  bidHref: (bidId: string) => string;
  labels: {
    bidder: string;
    result: string;
    decidedOf: string;
    legendChanged: string;
    status: Record<ResultStatus, string>;
    overall: Record<Overall, string>;
    bidStatus: Record<string, string>;
  };
}) {
  // Once finalized, show the bid's own result; before that, what the answers so far suggest
  const isFinal = (b: BidEvaluation) => b.bid_status !== "submitted" && b.bid_status !== "under_evaluation";
  return (
    <div className="overflow-x-auto rounded-2xl border bg-card shadow-xs">
      <table className="w-full min-w-[860px] border-collapse text-left">
        <thead>
          <tr className="border-b bg-muted/50">
            <th className="sticky left-0 z-10 bg-muted/95 px-4 py-3 text-sm font-semibold">{labels.bidder}</th>
            {codes.map((code) => (
              <th key={code} className="px-2 py-3 text-center align-bottom" title={titles[code]}>
                <div className="font-mono text-sm font-semibold">{code}</div>
                <div className="mx-auto line-clamp-2 max-w-[96px] text-[11px] leading-tight font-normal text-muted-foreground">
                  {titles[code]}
                </div>
              </th>
            ))}
            <th className="px-4 py-3 text-sm font-semibold">{labels.result}</th>
          </tr>
        </thead>
        <tbody>
          {bids.map((bid) => {
            const decided = bid.results.length - bid.undecided.length;
            return (
              <tr key={bid.bid_id} className="border-b last:border-0">
                <th scope="row" className="sticky left-0 z-10 bg-card px-4 py-3 text-left font-medium">
                  <Link href={bidHref(bid.bid_id)} className="block max-w-[210px] text-[15px] leading-snug hover:underline">
                    {bid.company}
                  </Link>
                  {bid.results.length > 0 && (
                    <span className="text-xs font-normal text-muted-foreground">
                      {fill(labels.decidedOf, { done: decided, total: bid.results.length })}
                    </span>
                  )}
                </th>
                {codes.map((code) => {
                  const r = bid.results.find((x) => x.code === code);
                  if (!r) {
                    return (
                      <td key={code} className="px-2 py-2 text-center text-muted-foreground">
                        —
                      </td>
                    );
                  }
                  const [, Icon] = resultTone(r.final_status);
                  const decidedCell = r.officer_status !== null;
                  return (
                    <td key={code} className="px-2 py-2 text-center">
                      <Link
                        href={`${bidHref(bid.bid_id)}#${code}`}
                        aria-label={`${bid.company}, ${code}: ${labels.status[r.final_status]}`}
                        title={r.system_reason}
                        className={cn(
                          "relative mx-auto grid size-11 place-items-center rounded-xl transition-transform hover:scale-105 focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none",
                          cellColour[r.final_status],
                          r.system_changed_since_decision && "ring-2 ring-warning",
                        )}
                      >
                        <Icon className="size-5" aria-hidden />
                        {decidedCell && (
                          <span
                            className="absolute -right-1 -bottom-1 grid size-4 place-items-center rounded-full bg-foreground/75 text-[9px] font-bold text-white ring-2 ring-card"
                            aria-hidden
                          >
                            ✓
                          </span>
                        )}
                        {r.system_changed_since_decision && (
                          <TriangleAlert className="absolute -top-1.5 -right-1.5 size-4 fill-card text-warning" aria-label={labels.legendChanged} />
                        )}
                      </Link>
                    </td>
                  );
                })}
                <td className="px-4 py-3">
                  {isFinal(bid) ? (
                    <BidStateBadge status={bid.bid_status} label={labels.bidStatus[bid.bid_status] ?? bid.bid_status} />
                  ) : (
                    <OverallBadge status={bid.suggested} label={labels.overall[bid.suggested]} />
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
