"use server";

import { refresh } from "next/cache";
import { redirect } from "next/navigation";

import { isLocale } from "@/i18n/config";

import { ApiError, apiFetch } from "./api";
import { getToken, requireUser } from "./auth";

const EDITORS = ["admin", "tender_officer"] as const;

export type CreateBidState = {
  ok?: boolean;
  error?: "duplicate" | "invalid" | "offline" | "forbidden";
  values?: { company: string; pan: string; gstin: string; officialBidId: string };
};

/** Record a bidder on a tender (POST /api/v1/tenders/{id}/bids). */
export async function createBid(_prev: CreateBidState, formData: FormData): Promise<CreateBidState> {
  const lang = String(formData.get("locale") ?? "en");
  await requireUser([...EDITORS], isLocale(lang) ? lang : "en");
  const tenderId = String(formData.get("tender_id"));
  const pan = String(formData.get("pan") ?? "").trim().toUpperCase();
  const gstin = String(formData.get("gstin") ?? "").trim().toUpperCase();
  const officialBidId = String(formData.get("official_bid_id") ?? "").trim();
  const values = { company: String(formData.get("company") ?? ""), pan, gstin, officialBidId };
  let bidId: string;

  try {
    const bid = await apiFetch<{ id: string }>(`/tenders/${tenderId}/bids`, {
      method: "POST",
      token: await getToken(),
      json: {
        company: { name: String(formData.get("company") ?? "").trim(), pan: pan || null, gstin: gstin || null },
        official_bid_id: officialBidId || null,
      },
    });
    bidId = bid.id;
  } catch (err) {
    if (err instanceof ApiError) {
      if (err.status === 409) return { error: "duplicate", values };
      if (err.status === 422) return { error: "invalid", values };
      if (err.status === 403) return { error: "forbidden", values };
    }
    return { error: "offline", values };
  }
  redirect(`/${isLocale(lang) ? lang : "en"}/officer/tenders/${tenderId}/bids/${bidId}`);
}

/** Set or change a tender's PWD region (PUT /api/v1/tenders/{id}/region); "" clears it. */
export async function setTenderRegion(tenderId: string, region: string, lang: string): Promise<{ ok: boolean }> {
  await requireUser([...EDITORS], isLocale(lang) ? lang : "en");
  try {
    await apiFetch(`/tenders/${tenderId}/region`, { method: "PUT", token: await getToken(), json: { region: region || null } });
  } catch {
    return { ok: false };
  }
  refresh();
  return { ok: true };
}
