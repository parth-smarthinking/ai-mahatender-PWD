import "server-only";

/*
  Price Evaluation: a filtered, LIVE view of Technical Evaluation. Nothing is copied or stored.

  Every page load reads the same backend data as Technical Evaluation:
    tenders   GET /tenders                       -> every tender, same order
    bidders   GET /tenders/{id}/bids              -> only bids finalised as QUALIFIED
    checks    GET /tenders/{id}/evaluation         -> that bid's current results
  A tender or bid deleted (or a bid no longer qualified) is simply gone on the next load; an old
  link then finds nothing and the page shows "not found". Links use database ids (a tender's
  reference may contain "/"), never names or references.

  Prices: `bids.quoted_amount`, set when the officer ranks the bids from their priced BOQs
  (lib/price-api.ts); until then, qualified bidders show as "sealed".
  The AI assessment, the bidder's city and the award note have no backend data yet: left empty,
  and the screens hide what is empty.
*/

import type { Localized } from "@/dummy-data/types";

import type { Region } from "./regions";

import { getTenderEvaluation, type BidEvaluation, type CriterionResult, type ResultStatus } from "./evaluation-api";
import { isUuid, listBids, listTenders, type BidView, type TenderView } from "./tenders-api";

// ------------------------------------------------------------------ shapes the screens use

export type ResultStage = "technical" | "financial" | "awarded";
export type Technical = "qualified" | "clarification" | "disqualified";
export type Level = "good" | "ok" | "warn";
export type AiLabel = "strong" | "acceptable" | "review";
export type CheckStatus = "met" | "not_met" | "unclear";

export interface CheckRow {
  code: string;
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
  technical: Technical;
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
  /** Planned or actual date of the financial opening (YYYY-MM-DD). */
  financialOpening: string;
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
const FINAL = new Set(["qualified", "disqualified", "withdrawn"]);

function checksOf(evaluation: BidEvaluation | undefined): CheckRow[] {
  return (evaluation?.results ?? []).flatMap((r: CriterionResult) => {
    const status = STATUS[r.final_status];
    if (!status) return []; // not applicable: not a check for this bidder
    const proof = r.evidence.find((e) => e.page !== null);
    return [{
      code: r.code,
      status,
      reason: same(r.officer_note || r.system_reason),
      source: proof ? { file: proof.filename, page: proof.page ?? 1 } : undefined,
    }];
  });
}

function toResult(tender: TenderView, bids: BidView[], evaluations: BidEvaluation[]): ResultTender {
  const byBid = new Map(evaluations.map((e) => [e.bid_id, e]));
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
    bidders: qualified.map((b) => ({
      code: b.id,
      name: b.company,
      city: b.officialBidId ?? "",
      technical: "qualified" as const,
      quoted: b.quotedAmount ?? undefined,
      checks: checksOf(byBid.get(b.id)),
    })),
    financialOpening: tender.bidEnd ?? tender.createdAt.slice(0, 10),
  };
}

async function load(tender: TenderView): Promise<ResultTender> {
  const [bids, evaluation] = await Promise.all([
    listBids(tender.id),
    getTenderEvaluation(tender.id).catch(() => undefined), // no evaluation yet: no checks
  ]);
  return toResult(tender, bids, evaluation?.bids ?? []);
}

/** Every tender of Technical Evaluation, with its qualified bidders. One tender that can't be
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

/**
 * Qualified bidders with an opened price, lowest first (L1, L2, ...): the order government
 * works rules require. `sealed` = qualified, price not opened yet; `others` = not ranked.
 */
export function rankBidders(result: ResultTender): { ranked: RankedBidder[]; sealed: ResultBidder[]; others: ResultBidder[] } {
  const estimate = result.tender.estimatedCost;
  const priced = result.bidders
    .filter((b): b is ResultBidder & { quoted: number } => b.technical === "qualified" && b.quoted !== undefined)
    .sort((a, b) => a.quoted - b.quoted);
  const l1 = priced[0]?.quoted ?? 0;
  // Equal prices share a rank (L1, L1, L2), as the backend ranks them (app/price/sheet.py)
  const distinct = [...new Set(priced.map((b) => b.quoted))];
  return {
    ranked: priced.map((b) => ({
      ...b,
      rank: distinct.indexOf(b.quoted) + 1,
      pct: estimate > 0 ? Math.round(((b.quoted - estimate) / estimate) * 1000) / 10 : 0,
      diffL1: b.quoted - l1,
    })),
    sealed: result.bidders.filter((b) => b.technical === "qualified" && b.quoted === undefined),
    others: result.bidders.filter((b) => b.technical !== "qualified"),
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
  /** Requirements that kept bidders from qualifying (not met or unclear), most common first. */
  reasons: { code: string; title: Localized; count: number }[];
  /** Qualified bidders' prices vs the estimate, per tender (empty `bidders` = prices sealed). */
  spreads: { id: string; title: string; bidders: { code: string; name: string; quoted: number; pct: number; l1: boolean }[] }[];
}

/** Numbers and chart data for the Reports page, from the same live results. */
export function reportsOverview(results: ResultTender[]): ReportsOverview {
  const all = results.flatMap((r) => r.bidders);
  const decided = results.filter((r) => r.bidders.length > 0);
  const ranked = results.map((r) => ({ r, ranked: rankBidders(r).ranked }));
  const priced = ranked.filter((x) => x.ranked.length > 0);

  const reasons = new Map<string, { code: string; title: Localized; count: number }>();
  for (const r of results) {
    for (const b of r.bidders.filter((x) => x.technical !== "qualified")) {
      for (const c of b.checks.filter((x) => x.status !== "met")) {
        const title = r.criteria.find((x) => x.code === c.code)?.title ?? same(c.code);
        const row = reasons.get(c.code) ?? { code: c.code, title, count: 0 };
        row.count += 1;
        reasons.set(c.code, row);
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
    reasons: [...reasons.values()].sort((a, b) => b.count - a.count || a.code.localeCompare(b.code)),
    spreads: priced.map(({ r, ranked: list }) => ({
      id: r.tender.id,
      title: r.tender.nameOfWork,
      bidders: list.map((b) => ({ code: b.code, name: b.name, quoted: b.quoted, pct: b.pct, l1: b.rank === 1 })),
    })),
  };
}
