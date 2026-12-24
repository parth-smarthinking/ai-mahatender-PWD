"use server";

import { refresh } from "next/cache";
import { redirect } from "next/navigation";

import { isLocale } from "@/i18n/config";

import { ApiError, apiFetch } from "./api";
import { getToken, requireUser } from "./auth";

const EDITORS = ["admin", "tender_officer"] as const;

export type CreateTenderState = {
  error?: "duplicate" | "invalid" | "offline" | "forbidden" | "noDepartment";
  detail?: string;
  values?: Record<string, string>; // what was typed, so the form can show it again after an error
};

/** Create a draft tender (POST /api/v1/tenders), then open it. */
export async function createTender(_prev: CreateTenderState, formData: FormData): Promise<CreateTenderState> {
  const lang = String(formData.get("locale") ?? "en");
  const locale = isLocale(lang) ? lang : "en";
  const user = await requireUser([...EDITORS], locale);

  const num = (key: string) => {
    const v = String(formData.get(key) ?? "").trim();
    return v === "" ? null : v;
  };
  const bidEnd = num("bid_end"); // yyyy-mm-dd from the date picker
  const values = Object.fromEntries(
    ["reference_no", "title", "completion_months", "bid_end", "region"].map((k) => [k, String(formData.get(k) ?? "")]),
  );
  let createdId: string;
  try {
    const tender = await apiFetch<{ id: string }>("/tenders", {
      method: "POST",
      token: await getToken(),
      json: {
        reference_no: String(formData.get("reference_no") ?? "").trim(),
        title: String(formData.get("title") ?? "").trim(),
        estimated_cost: num("estimated_cost"), // sent as text: exact rupees, no float rounding
        emd_amount: num("emd_amount"),
        completion_months: num("completion_months") ? Number(num("completion_months")) : null,
        region: num("region"), // PWD region code, or not set
        // Bids close at 5 pm India time on the chosen day (usual Mahatenders practice)
        bid_submission_end: bidEnd ? `${bidEnd}T17:00:00+05:30` : null,
        // Admins have no fixed department in the backend rule; use their own (the pilot's)
        department_id: user.role === "admin" ? user.departmentId : undefined,
      },
    });
    createdId = tender.id;
  } catch (err) {
    if (err instanceof ApiError) {
      if (err.status === 409) return { error: "duplicate", values };
      if (err.status === 422) return { error: "invalid", detail: err.detail, values };
      if (err.status === 403) return { error: "forbidden", values };
      if (err.status === 400) return { error: "noDepartment", values };
    }
    return { error: "offline", values };
  }
  redirect(`/${locale}/officer/tenders/${createdId}`);
}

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
