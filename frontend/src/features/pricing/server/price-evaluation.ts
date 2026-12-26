import "server-only";

/*
  Price Evaluation: a LIVE view of Technical Evaluation. Nothing is copied or stored.

  Every page load reads the same backend data as Technical Evaluation:
    tenders   GET /tenders                       -> every tender, same order
    bidders   GET /tenders/{id}/bids              -> every bid that is not withdrawn
    checks    GET /tenders/{id}/evaluation         -> that bid's current results
  Counts use the same rule as Home (bidOutcome). Prices and the ranking are only for bids
  finalised as QUALIFIED (rankBidders).
  A tender or bid deleted (or a bid withdrawn) is simply gone on the next load; an old
  link then finds nothing and the page shows "not found". Links use database ids (a tender's
  reference may contain "/"), never names or references.

  Prices: `bids.quoted_amount`, set when the officer ranks the bids from their priced BOQs
  (features/pricing/server/queries.ts); until then, qualified bidders show as "sealed".
  The AI assessment, the bidder's city and the award note have no backend data yet: left empty,
  and the screens hide what is empty.
*/

import type { Localized } from "@/dummy-data/types";

import type { Region } from "@/lib/regions";

import { getTenderEvaluation, type ApiBidStatus, type BidEvaluation, type CriterionResult, type ResultStatus } from "@/lib/evaluation-api";
import { isUuid, listBids, listTenders, type BidView, type TenderView } from "@/lib/tenders-api";

// ------------------------------------------------------------------ shapes the screens use

export type ResultStage = "technical" | "financial" | "awarded";
export type Outcome = "qualified" | "disqualified" | "clarification" | "pending"; // pending: not checked yet
export type Level = "good" | "ok" | "warn";
export type AiLabel = "strong" | "acceptable" | "review";
export type CheckStatus = "met" | "not_met" | "unclear";

export interface CheckRow {
  code: string;
  mandatory: boolean;
  status: CheckStatus;
  reason: Localized;
  source?: { file: string; page: number };
}

export interface AiNote {
  level: Level;
  text: Localized;
}

export interface Assessment {
  label: AiLabel;
  similarWork: AiNote;
  capacity: AiNote;
  /** Only once prices are opened. */
  price?: AiNote;
  concerns: Localized[];
}

export interface ResultBidder {
  code: string; // the bid's id: used in links
  name: string;
  city: string;
  technical: Outcome;
  /** The officer has given the final result; until then `technical` is what the answers suggest. */
  isFinal: boolean;
  /** Known after the financial opening, and only for qualified bidders. */
  quoted?: number;
  checks: CheckRow[];
  /** One line on why a bidder is not (yet) qualified. */
  mainReason?: Localized;
  assessment?: Assessment;
}

export interface PriceTender {
  id: string; // the tender's reference, shown to people
  nameOfWork: string;
  district: string;
  estimatedCost: number;
}

export interface ResultTender {
  key: string; // the tender's database id: used in links
  // For the region and date filters (same as Technical Evaluation)
  region: Region | null;
  bidEnd: string | null; // YYYY-MM-DD
  createdAt: string; // YYYY-MM-DD
  tender: PriceTender;
  stage: ResultStage;
  criteria: { code: string; title: Localized }[];
  bidders: ResultBidder[];
  award?: { bidderCode: string; date: string; note: Localized };
}

export interface RankedBidder extends ResultBidder {
  rank: number; // 1 = L1
  quoted: number;
  pct: number; // vs estimate, signed: -4.2 = 4.2% below
  diffL1: number; // rupees more than L1 (0 for L1)
}

// ------------------------------------------------------------------ live data

const same = (text: string): Localized => ({ en: text, mr: text }); // backend reasons are English
const STATUS: Partial<Record<ResultStatus, CheckStatus>> = { MET: "met", NOT_MET: "not_met", UNCLEAR: "unclear" };
const FINAL = new Set(["qualified", "disqualified"]);

/** The bid's final result once finalized; before that, what the answers so far suggest. */
export function bidOutcome(bid: Pick<BidEvaluation, "bid_status" | "suggested">): Outcome {
  if (bid.bid_status === "qualified" || bid.bid_status === "disqualified") return bid.bid_status;
  if (bid.bid_status === "clarification_requested") return "clarification";
  const map = { QUALIFIED: "qualified", DISQUALIFIED: "disqualified", CLARIFICATION_NEEDED: "clarification" } as const;
  return bid.suggested === "NOT_EVALUATED" ? "pending" : map[bid.suggested];
}

function checksOf(evaluation: BidEvaluation | undefined): CheckRow[] {
  return (evaluation?.results ?? []).flatMap((r: CriterionResult) => {
    const status = STATUS[r.final_status];
    if (!status) return []; // not applicable: not a check for this bidder
    const proof = r.evidence.find((e) => e.page !== null);
    return [{
      code: r.code,
      mandatory: r.mandatory,
      status,
      reason: same(r.officer_note || r.system_reason),
      source: proof ? { file: proof.filename, page: proof.page ?? 1 } : undefined,
    }];
  });
}

function toBidder(bid: BidView, evaluation: BidEvaluation | undefined): ResultBidder {
  const technical = bidOutcome({ bid_status: bid.status as ApiBidStatus, suggested: evaluation?.suggested ?? "NOT_EVALUATED" });
  const checks = checksOf(evaluation);
  const missed = checks.filter((c) => c.mandatory && c.status !== "met");
  return {
    code: bid.id,
    name: bid.company,
    city: bid.officialBidId ?? "",
    technical,
    isFinal: FINAL.has(bid.status),
    quoted: bid.status === "qualified" ? (bid.quotedAmount ?? undefined) : undefined,
    checks,
    mainReason: technical === "qualified" ? undefined : (missed.find((c) => c.status === "not_met") ?? missed[0])?.reason,
  };
}

function toResult(tender: TenderView, allBids: BidView[], evaluations: BidEvaluation[]): ResultTender {
  const byBid = new Map(evaluations.map((e) => [e.bid_id, e]));
  const bids = allBids.filter((b) => b.status !== "withdrawn");
  const open = bids.filter((b) => !FINAL.has(b.status));
  const qualified = bids.filter((b) => b.status === "qualified");
  const criteria = new Map<string, Localized>();
  for (const e of evaluations) for (const r of e.results) if (!criteria.has(r.code)) criteria.set(r.code, same(r.title));
  return {
    key: tender.id,
    region: tender.region,
    bidEnd: tender.bidEnd,
    createdAt: tender.createdAt,
    tender: { id: tender.reference, nameOfWork: tender.title, district: "", estimatedCost: tender.estimatedCost },
    // Prices are opened once every bid has its final technical result
    stage: qualified.length > 0 && open.length === 0 ? "financial" : "technical",
    criteria: [...criteria].map(([code, title]) => ({ code, title })),
    bidders: bids.map((b) => toBidder(b, byBid.get(b.id))),
  };
}

async function load(tender: TenderView): Promise<ResultTender> {
  const [bids, evaluation] = await Promise.all([
    listBids(tender.id),
    getTenderEvaluation(tender.id).catch(() => undefined), // no evaluation yet: no checks
  ]);
  return toResult(tender, bids, evaluation?.bids ?? []);
}

/** Every tender of Technical Evaluation, with its bidders. One tender that can't be
 *  loaded is left out; the others still show. */
export async function getResultTenders(): Promise<ResultTender[]> {
  let tenders: TenderView[];
  try {
    tenders = await listTenders();
  } catch {
    return [];
  }
  const loaded = await Promise.allSettled(tenders.map(load));
  return loaded.flatMap((r) => (r.status === "fulfilled" ? [r.value] : []));
}

/** One tender by its database id; undefined when it no longer exists. */
export async function getResultTender(id: string): Promise<ResultTender | undefined> {
  if (!isUuid(id)) return undefined;
  try {
    const tender = (await listTenders()).find((t) => t.id === id);
    return tender ? await load(tender) : undefined;
  } catch {
    return undefined;
  }
}

const passed = (b: ResultBidder) => b.isFinal && b.technical === "qualified";

/**
 * Bidders finalised as qualified with an opened price, lowest first (L1, L2, ...): the order
 * government works rules require. `sealed` = qualified, price not opened yet; `others` = not
 * ranked (not qualified, or no final result yet).
 */
export function rankBidders(result: ResultTender): { ranked: RankedBidder[]; sealed: ResultBidder[]; others: ResultBidder[] } {
  const estimate = result.tender.estimatedCost;
  const priced = result.bidders
    .filter((b): b is ResultBidder & { quoted: number } => passed(b) && b.quoted !== undefined)
    .sort((a, b) => a.quoted - b.quoted);
  const l1 = priced[0]?.quoted ?? 0;
  // Equal prices share a rank (L1, L1, L2), as the backend ranks them (app/modules/pricing/sheet.py)
  const distinct = [...new Set(priced.map((b) => b.quoted))];
  return {
    ranked: priced.map((b) => ({
      ...b,
      rank: distinct.indexOf(b.quoted) + 1,
      pct: estimate > 0 ? Math.round(((b.quoted - estimate) / estimate) * 1000) / 10 : 0,
      diffL1: b.quoted - l1,
    })),
    sealed: result.bidders.filter((b) => passed(b) && b.quoted === undefined),
    others: result.bidders.filter((b) => !passed(b)),
  };
}

// ------------------------------------------------------------------ reports overview

export interface ReportsOverview {
  tenders: number;
  bidders: number;
  qualified: number;
  /** Average of L1's % vs estimate over tenders with prices opened (null if none). */
  avgL1Pct: number | null;
  /** Estimate minus L1, summed over tenders with prices opened. */
  savings: number | null;
  outcomes: { id: string; title: string; qualified: number; clarification: number; disqualified: number }[];
  /** Compulsory requirements that are not met or unclear, most common first (at most 10). */
  reasons: { code: string; title: Localized; count: number }[];
  /** Qualified bidders' prices vs the estimate, per tender (empty `bidders` = prices sealed). */
  spreads: { id: string; title: string; bidders: { code: string; name: string; quoted: number; pct: number; l1: boolean }[] }[];
}

/** Numbers and chart data for the Reports page, from the same live results. */
export function reportsOverview(results: ResultTender[]): ReportsOverview {
  // Bidders whose documents were checked; the others have no result to count yet
  const checked = (r: ResultTender) => r.bidders.filter((b) => b.technical !== "pending");
  const all = results.flatMap(checked);
  const decided = results.filter((r) => checked(r).length > 0);
  const ranked = results.map((r) => ({ r, ranked: rankBidders(r).ranked }));
  const priced = ranked.filter((x) => x.ranked.length > 0);

  const reasons = new Map<string, { code: string; title: Localized; count: number }>();
  for (const r of results) {
    for (const b of r.bidders.filter((x) => x.technical !== "qualified")) {
      for (const c of b.checks.filter((x) => x.mandatory && x.status !== "met")) {
        const title = r.criteria.find((x) => x.code === c.code)?.title ?? same(c.code);
        // By title: "R3" is another requirement in every tender
        const row = reasons.get(title.en) ?? { code: c.code, title, count: 0 };
        row.count += 1;
        reasons.set(title.en, row);
      }
    }
  }

  return {
    tenders: decided.length,
    bidders: all.length,
    qualified: all.filter((b) => b.technical === "qualified").length,
    avgL1Pct: priced.length
      ? Math.round((priced.reduce((sum, x) => sum + x.ranked[0].pct, 0) / priced.length) * 10) / 10
      : null,
    savings: priced.length
      ? priced.reduce((sum, x) => sum + (x.r.tender.estimatedCost - x.ranked[0].quoted), 0)
      : null,
    outcomes: decided.map((r) => ({
      id: r.tender.id,
      title: r.tender.nameOfWork,
      qualified: r.bidders.filter((b) => b.technical === "qualified").length,
      clarification: r.bidders.filter((b) => b.technical === "clarification").length,
      disqualified: r.bidders.filter((b) => b.technical === "disqualified").length,
    })),
    reasons: [...reasons.values()].sort((a, b) => b.count - a.count || a.code.localeCompare(b.code)).slice(0, 10),
    spreads: priced.map(({ r, ranked: list }) => ({
      id: r.tender.id,
      title: r.tender.nameOfWork,
      bidders: list.map((b) => ({ code: b.code, name: b.name, quoted: b.quoted, pct: b.pct, l1: b.rank === 1 })),
    })),
  };
}
