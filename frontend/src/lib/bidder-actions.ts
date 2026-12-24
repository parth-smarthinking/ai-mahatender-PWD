"use server";

import { refresh } from "next/cache";
import { redirect } from "next/navigation";

import { isLocale, type Locale } from "@/i18n/config";

import { ApiError, apiFetch } from "./api";
import { getToken, requireUser } from "./auth";
import type { ActionState } from "./evaluation-actions";
import type { Precheck } from "./bidder-api";

/*
  Bidder buttons and forms (feature B). Each runs on the Next.js server and calls FastAPI
  with the bidder's token. The backend checks the role and the firm again on every call.
*/

async function bidder(formData: FormData): Promise<{ token?: string; locale: Locale }> {
  const lang = String(formData.get("locale") ?? "en");
  const locale = isLocale(lang) ? lang : "en";
  await requireUser(["bidder"], locale);
  return { token: await getToken(), locale };
}

function failed(err: unknown, values?: Record<string, string>): ActionState {
  if (err instanceof ApiError) {
    if (err.status === 422 || err.status === 400) return { error: "invalid", detail: err.detail, values };
    if (err.status === 409 || err.status === 404) return { error: "conflict", detail: err.detail, values };
    if (err.status === 403 || err.status === 401) return { error: "forbidden", values };
  }
  return { error: "offline", values };
}

const text = (formData: FormData, key: string) => String(formData.get(key) ?? "").trim();

/**
 * Register my firm (once). If the PAN is already registered the backend refuses (409) and
 * says to ask the administrator: we show that message and offer no way around it, because
 * anyone could otherwise type a competitor's PAN.
 */
export async function registerCompany(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token } = await bidder(formData);
  const values = {
    name: text(formData, "name"),
    pan: text(formData, "pan").toUpperCase(),
    gstin: text(formData, "gstin").toUpperCase(),
  };
  try {
    await apiFetch("/bidder/company", {
      method: "POST",
      token,
      json: { name: values.name, pan: values.pan, gstin: values.gstin || null },
    });
  } catch (err) {
    return failed(err, values);
  }
  refresh();
  return { ok: true };
}

/** Start a pre-check against a published tender, then open it. */
export async function startPrecheck(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, locale } = await bidder(formData);
  let created: Precheck;
  try {
    created = await apiFetch<Precheck>(`/bidder/tenders/${text(formData, "tender_id")}/prechecks`, { method: "POST", token });
  } catch (err) {
    return failed(err);
  }
  redirect(`/${locale}/bidder/check/${created.id}`);
}

/** Remove a file from the check (for example a blurry scan, before uploading a better one). */
export async function removePrecheckFile(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token } = await bidder(formData);
  try {
    await apiFetch(`/bidder/prechecks/${text(formData, "precheck_id")}/documents/${text(formData, "document_id")}`, {
      method: "DELETE",
      token,
    });
  } catch (err) {
    return failed(err);
  }
  refresh();
  return { ok: true };
}

/** Build the checklist again from the files as they are now. */
export async function runPrecheck(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token } = await bidder(formData);
  try {
    await apiFetch(`/bidder/prechecks/${text(formData, "precheck_id")}/run`, { method: "POST", token });
  } catch (err) {
    return failed(err);
  }
  refresh();
  return { ok: true };
}
