import "server-only";

import { ApiError, apiFetch } from "./api";
import { getToken } from "./auth";
import type { ApiDocument } from "./tenders-api";

/** Documents missing from a bid, asked for from the bidder by email or letter (one per bid). */
export interface Shortfall {
  id: string;
  bid_id: string;
  missing: { name: string; reason: string; criterion_id: string | null; received: boolean; documents: string[] }[];
  email: string | null; // null: the officer shares the letter by hand
  reply_by: string | null; // YYYY-MM-DD
  email_status: "queued" | "sent" | "failed" | "by_hand";
  email_error: string | null;
  sent_at: string | null;
  created_at: string;
  resolved_at: string | null;
  documents: ApiDocument[]; // files uploaded to the bid since the shortfall was sent
}

/** A requirement that is not met or not verified, with a reason that can go to the bidder. */
export interface ShortfallItem {
  criterion_id: string;
  name: string;
  reason: string;
  status: "Missing or not met" | "Not verified"; // the letter's own words, always English
  ticked: boolean; // false: the system finds it in order now, only an older answer is open
}

/** What the letter says, part by part, as the Word and PDF files say it. Always English. */
export interface LetterText {
  office: string;
  before: [string, string][]; // ["Date", "24-12-2026"], above the text
  opening: string;
  rows: string[][]; // number, document, status, reason, tender page
  closing: string[];
  sign: string[];
}

/** The letter of the shortfall that was raised; null if there is none. */
export async function getLetterText(tenderId: string, bidId: string): Promise<LetterText | null> {
  try {
    return await apiFetch<LetterText>(`/tenders/${tenderId}/bids/${bidId}/shortfall/letter/text`, { token: await getToken() });
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
  }
}

export async function getShortfallItems(tenderId: string, bidId: string): Promise<ShortfallItem[]> {
  return apiFetch<ShortfallItem[]>(`/tenders/${tenderId}/bids/${bidId}/shortfall/items`, { token: await getToken() });
}

export async function getShortfall(tenderId: string, bidId: string): Promise<Shortfall | null> {
  return apiFetch<Shortfall | null>(`/tenders/${tenderId}/bids/${bidId}/shortfall`, { token: await getToken() });
}
