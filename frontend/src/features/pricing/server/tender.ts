import "server-only";

/*
  One tender for the price pages: who bid, whether each passed the document check, and why
  not (one line; the checks themselves are on the technical pages). Read live from the technical evaluation; nothing is copied. The prices are in
  queries.ts.
*/

import { cache } from "react";

import { getTenderEvaluation, type BidEvaluation, type ResultStatus } from "@/lib/evaluation-api";
import { getTenderById, listBids, type BidView, type TenderView } from "@/lib/tenders-api";

import type { PriceStage, PriceState } from "./queries";

/** What an officer decided. Until then: something is to be clarified, or it is not decided yet. */
export type Outcome = "qualified" | "disqualified" | "clarification" | "pending";

export interface PricedBid {
  id: string;
  company: string;
  outcome: Outcome;
  /** Why it is not (yet) qualified, if an answer says so. */
  reason: string | null;
}

const MISSED: ResultStatus[] = ["NOT_MET", "UNCLEAR"];
const WAITING = ["clarification_requested", "shortfall"];

function outcomeOf(bid: BidView, evaluation: BidEvaluation | undefined): Outcome {
  if (bid.status === "qualified" || bid.status === "disqualified") return bid.status;
  return WAITING.includes(bid.status) || evaluation?.suggested === "CLARIFICATION_NEEDED" ? "clarification" : "pending";
}

function toBid(bid: BidView, evaluation: BidEvaluation | undefined): PricedBid {
  const missed = (evaluation?.results ?? []).filter((r) => r.mandatory && MISSED.includes(r.final_status));
  const worst = missed.find((r) => r.final_status === "NOT_MET") ?? missed[0];
  const outcome = outcomeOf(bid, evaluation);
  return {
    id: bid.id,
    company: bid.company,
    outcome,
    reason: outcome === "qualified" || !worst ? null : worst.officer_note || worst.system_reason,
  };
}

/** The tender and its bids (not the withdrawn ones); undefined if it does not exist. */
export const getPricedTender = cache(async (id: string): Promise<{ tender: TenderView; bids: PricedBid[] } | undefined> => {
  const tender = await getTenderById(id);
  if (!tender) return undefined;
  const [bids, evaluation] = await Promise.all([listBids(id), getTenderEvaluation(id)]);
  const checked = new Map(evaluation.bids.map((e) => [e.bid_id, e]));
  return {
    tender,
    bids: bids.filter((b) => b.status !== "withdrawn").map((b) => toBid(b, checked.get(b.id))),
  };
});

/** The word for where the tender stands, as in the list. */
export function stageOf(tender: TenderView, price: PriceState): PriceStage {
  if (tender.status === "awarded") return "awarded";
  return price.ranking || price.bidders.some((b) => b.file) ? "prices" : "technical";
}
