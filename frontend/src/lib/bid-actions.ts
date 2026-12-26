"use server";

import { refresh } from "next/cache";

import { isLocale } from "@/i18n/config";

import { ApiError, apiFetch } from "./api";
import { getToken, requireUser } from "./auth";
import type { ActionState } from "./evaluation-actions";

/**
 * "Pass all" of one of the four checks: one decision for every item that waits, each recorded
 * by itself. `clear` are the ones the system passed; the others (`item`) need the reason.
 */
export async function passAll(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const lang = String(formData.get("locale") ?? "en");
  await requireUser(["admin", "tender_officer", "evaluator"], isLocale(lang) ? lang : "en");
  const token = await getToken();
  const note = String(formData.get("note") ?? "").trim();
  const path = `/tenders/${formData.get("tender_id")}/bids/${formData.get("bid_id")}/evaluation`;
  const decisions = [
    ...formData.getAll("item").map((id) => ({ id: String(id), note })),
    ...formData.getAll("clear").map((id) => ({ id: String(id), note: null })),
  ];
  try {
    for (const one of decisions) {
      await apiFetch(`${path}/${one.id}`, { method: "PUT", token, json: { status: "MET", note: one.note } });
    }
  } catch (err) {
    if (!(err instanceof ApiError)) throw err;
    refresh(); // the ones before it are decided
    const error = err.status === 401 || err.status === 403 ? "forbidden"
      : err.status === 404 || err.status === 409 ? "conflict"
      : err.status === 400 || err.status === 422 ? "invalid" : "offline";
    return { error, detail: error === "offline" ? undefined : err.detail, values: { note } };
  }
  refresh();
  return { ok: true };
}

/** The officer's own reading of one value of a bidder's document. It is kept beside the AI's
 *  reading, and the bid has to be verified again. */
export async function correctValue(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const lang = String(formData.get("locale") ?? "en");
  await requireUser(["admin", "tender_officer"], isLocale(lang) ? lang : "en");
  const value = String(formData.get("value") ?? "").trim();
  const path = `/tenders/${formData.get("tender_id")}/bids/${formData.get("bid_id")}/documents/${formData.get("document_id")}/facts`;
  try {
    await apiFetch(path, { method: "PUT", token: await getToken(), json: { [String(formData.get("field"))]: value } });
  } catch (err) {
    if (!(err instanceof ApiError)) throw err;
    const error = err.status === 401 || err.status === 403 ? "forbidden"
      : err.status === 404 || err.status === 409 ? "conflict"
      : err.status === 400 || err.status === 422 ? "invalid" : "offline";
    return { error, detail: error === "offline" ? undefined : err.detail, values: { value } };
  }
  refresh();
  return { ok: true };
}
