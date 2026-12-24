"use server";

import { refresh } from "next/cache";

import { isLocale } from "@/i18n/config";

import { ApiError, apiFetch } from "./api";
import { getToken, requireUser } from "./auth";
import type { ActionState } from "./evaluation-actions";

async function send(formData: FormData, method: "POST" | "PUT", path: string, json?: unknown): Promise<ActionState> {
  const lang = String(formData.get("locale") ?? "en");
  await requireUser(["admin", "tender_officer"], isLocale(lang) ? lang : "en");
  const bid = `/tenders/${formData.get("tender_id")}/bids/${formData.get("bid_id")}/signatures`;
  try {
    await apiFetch(`${bid}${path}`, { method, token: await getToken(), json });
  } catch (err) {
    if (!(err instanceof ApiError)) throw err;
    const error = err.status === 401 || err.status === 403 ? "forbidden"
      : err.status === 404 || err.status === 409 ? "conflict"
      : err.status === 400 || err.status === 422 ? "invalid" : "offline";
    return { error, detail: error === "offline" ? undefined : err.detail };
  }
  refresh();
  return { ok: true };
}

/** Search the bidder's files for signatures, in the background. Decisions made before are kept. */
export async function findSignatures(_prev: ActionState, formData: FormData): Promise<ActionState> {
  return send(formData, "POST", "/find");
}

/** The officer's answer for one signature; the ones that are almost the same picture follow it. */
export async function decideSignature(_prev: ActionState, formData: FormData): Promise<ActionState> {
  return send(formData, "PUT", `/${formData.get("signature_id")}`, {
    status: formData.get("status"),
    side: formData.get("side"),
    also: formData.getAll("also"),
  });
}
