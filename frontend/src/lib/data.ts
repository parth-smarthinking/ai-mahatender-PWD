import "server-only";

/*
  The only place pages get their data from.

  LIVE from the backend:  tenders, bids, documents (step 4)   -> lib/tenders-api.ts
                          criteria + evaluation (steps 6-7)    -> lib/evaluation-api.ts
                          bidder firm, tenders, pre-check (feature B) -> lib/bidder-api.ts
                          Price Evaluation + Reports figures: live, filtered (price-evaluation.ts)
  STILL SAMPLE:           the bidder document vault and the help desk (no backend yet)

  The price/report sample is attached to a REAL tender by its reference number: if the
  backend has a tender "PWDE-2026-001", its prices and reports come from dummy-data. Only
  with SHOW_SAMPLE_DATA=true (a demo): on a real system invented prices must never appear.
*/

import {
  helpAnswers,
  pwde2026001,
  vaultDocuments,
  type TenderDetail,
} from "@/dummy-data";

import { getTenderEvaluation, type BidEvaluation, type TenderEvaluation } from "./evaluation-api";
import { getResultTenders, reportsOverview, type ReportsOverview } from "./price-evaluation";
import { getTenderById, listBids, listTenders, type TenderView } from "./tenders-api";

/** Quotes more than this % below the estimate are flagged (domain/criteria_template). */
export const ABNORMALLY_LOW_PCT = 10;

/** Price and report samples, keyed by tender reference number. */
const evaluationSamples: Record<string, TenderDetail> =
  process.env.SHOW_SAMPLE_DATA === "true" ? { [pwde2026001.tender.id]: pwde2026001 } : {};

// ------------------------------------------------------------------ officer: live tenders

export { getTenderById as getTender, listTenders as getOfficerTenders };
export type { TenderView };

/** Does this tender have sample prices and reports to show? */
export function hasSample(reference: string): boolean {
  return reference in evaluationSamples;
}

/**
 * Sample prices/reports of a real tender (route id = backend UUID).
 * Returns undefined if the tender is unknown/not visible, or has no sample.
 */
export async function getTenderDetail(id: string): Promise<TenderDetail | undefined> {
  // A sample opened by its reference ("PWDE-2026-001"): the backend doesn't have that tender.
  if (id in evaluationSamples) return evaluationSamples[id];
  const tender = await getTenderById(id);
  return tender ? evaluationSamples[tender.reference] : undefined;
}

export interface EvaluationPreview {
  tender: TenderView; // real tender (id = UUID for links)
  detail: TenderDetail; // sample prices and reports
}

/** Real tenders that have sample reports to show (Reports page, until backend step 8). */
export async function getEvaluationPreviews(): Promise<EvaluationPreview[]> {
  const tenders = await listTenders();
  return tenders.filter((t) => hasSample(t.reference)).map((t) => ({ tender: t, detail: evaluationSamples[t.reference] }));
}

export interface ReportTender {
  id: string; // route id: the backend UUID, or the sample's reference if the backend doesn't have it
  reference: string;
  title: string;
  sample: boolean; // true = shown from sample data alone
}

/**
 * Tenders with reports (Reports page). A sample whose tender is in the backend links to the
 * real tender; otherwise the sample is shown on its own, so a demo page is never empty.
 */
export async function getReportTenders(): Promise<ReportTender[]> {
  const real = await getEvaluationPreviews();
  const linked = new Set(real.map((p) => p.tender.reference));
  return [
    ...real.map(({ tender: t }) => ({ id: t.id, reference: t.reference, title: t.title, sample: false })),
    ...Object.entries(evaluationSamples)
      .filter(([reference]) => !linked.has(reference))
      .map(([reference, d]) => ({ id: reference, reference, title: d.tender.nameOfWork, sample: true })),
  ];
}

// ------------------------------------------------------------------ officer: Price Evaluation (LIVE)
// A filtered view of Technical Evaluation: see lib/price-evaluation.ts.

export {
  getResultTender,
  getResultTenders,
  rankBidders,
  type RankedBidder,
  type ReportsOverview,
  type ResultBidder,
  type ResultTender,
} from "./price-evaluation";

/** Numbers and chart data for the Reports page, from the live Price Evaluation results. */
export async function getReportsOverview(): Promise<ReportsOverview> {
  return reportsOverview(await getResultTenders());
}

// ------------------------------------------------------------------ officer: live evaluation

export interface LiveEvaluation {
  tender: TenderView;
  evaluation: TenderEvaluation;
}

/**
 * Tenders with at least one checked bid, and their results (home page). Decided by the bids,
 * not by the tender's status: bidders are verified one by one while a tender is still a draft.
 * One tender that can't be loaded is left out; the others still show.
 */
export async function getLiveEvaluations(tenders: TenderView[]): Promise<LiveEvaluation[]> {
  const loaded = await Promise.allSettled(
    tenders
      .filter((t) => t.status !== "cancelled")
      .map(async (tender) => ({ tender, evaluation: await getTenderEvaluation(tender.id) })),
  );
  return loaded.flatMap((r) => (r.status === "fulfilled" && r.value.evaluation.bids.length > 0 ? [r.value] : []));
}

export type Outcome = "qualified" | "disqualified" | "clarification" | "pending";

/** The bid's final result once finalized; before that, what the answers so far suggest. */
export function bidOutcome(bid: BidEvaluation): Outcome {
  if (bid.bid_status === "qualified" || bid.bid_status === "disqualified") return bid.bid_status;
  if (bid.bid_status === "clarification_requested") return "clarification";
  const map = { QUALIFIED: "qualified", DISQUALIFIED: "disqualified", CLARIFICATION_NEEDED: "clarification" } as const;
  return bid.suggested === "NOT_EVALUATED" ? "pending" : map[bid.suggested];
}

export type AttentionItem =
  | { kind: "decide"; tenderId: string; reference: string; bidId: string; bidder: string; checks: number }
  | { kind: "lowBid"; tenderId: string; reference: string; bidId: string; bidder: string; pctBelow: number };

export function pctBelowEstimate(quoted: number, estimate: number): number {
  return ((estimate - quoted) / estimate) * 100;
}

/** Bids the officer can still decide. The others are final, or wait for the bidder. */
const UNDECIDED = new Set(["submitted", "under_evaluation"]);

/**
 * Things an officer should act on: checked bids with answers still to decide, and qualified
 * bids whose opened price is unusually low. The list of live evaluations is passed in, so the
 * home page fetches it only once.
 */
export async function getAttentionItems(live: LiveEvaluation[]): Promise<AttentionItem[]> {
  const items: AttentionItem[] = [];
  for (const { tender, evaluation } of live) {
    for (const bid of evaluation.bids) {
      if (UNDECIDED.has(bid.bid_status) && bid.results.length > 0 && bid.undecided.length > 0) {
        const base = { tenderId: tender.id, reference: tender.reference, bidId: bid.bid_id, bidder: bid.company };
        items.push({ kind: "decide", ...base, checks: bid.undecided.length });
      }
    }
  }
  const priced = live.filter(({ evaluation }) => evaluation.bids.some((b) => b.bid_status === "qualified"));
  const quotes = await Promise.all(priced.map(({ tender }) => listBids(tender.id).catch(() => [])));
  priced.forEach(({ tender }, i) => {
    for (const bid of quotes[i]) {
      if (bid.status !== "qualified" || bid.quotedAmount === null || !tender.estimatedCost) continue;
      const below = pctBelowEstimate(bid.quotedAmount, tender.estimatedCost);
      if (below > ABNORMALLY_LOW_PCT) {
        const base = { tenderId: tender.id, reference: tender.reference, bidId: bid.id, bidder: bid.company };
        items.push({ kind: "lowBid", ...base, pctBelow: Math.round(below) });
      }
    }
  });
  return items;
}

// ------------------------------------------------------------------ bidder side (sample)
// Live bidder pages (tenders, firm, pre-check) use lib/bidder-api.ts. The document vault and
// the help desk have no backend yet, so they stay on sample data.

export async function getVaultDocuments() {
  return vaultDocuments;
}

export async function getHelpAnswers() {
  return helpAnswers;
}
