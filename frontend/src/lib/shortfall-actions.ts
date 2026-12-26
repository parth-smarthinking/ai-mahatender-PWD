"use server";

import { refresh } from "next/cache";

import { isLocale } from "@/i18n/config";

import { ApiError, apiFetch } from "./api";
import { getToken, requireUser, type Role } from "./auth";
import type { ActionState } from "./evaluation-actions";
import type { LetterText } from "./shortfall-api";

/*
  The shortfall buttons: send the email, resend it after a failure, and close the shortfall
  once the remaining documents are verified. No AI here. FastAPI checks the role and the rules
  again; these checks only give a quicker message.
*/

const OFFICERS: Role[] = ["admin", "tender_officer"];

type Missing = { name: string; reason: string; criterion_id: string | null };

async function caller(formData: FormData) {
  const lang = String(formData.get("locale") ?? "en");
  await requireUser(OFFICERS, isLocale(lang) ? lang : "en");
  const path = `/tenders/${String(formData.get("tender_id"))}/bids/${String(formData.get("bid_id"))}/shortfall`;
  return { token: await getToken(), path };
}

function failed(err: unknown): ActionState {
  if (err instanceof ApiError) {
    if (err.status === 422 || err.status === 400) return { error: "invalid", detail: err.detail };
    if (err.status === 409 || err.status === 404) return { error: "conflict", detail: err.detail };
    if (err.status === 403 || err.status === 401) return { error: "forbidden" };
  }
  return { error: "offline" };
}

function missingFrom(formData: FormData): Missing[] {
  try {
    const list = JSON.parse(String(formData.get("missing") ?? "[]")) as Missing[];
    return list
      .map((m) => ({ name: String(m.name ?? "").trim(), reason: String(m.reason ?? "").trim(), criterion_id: m.criterion_id || null }))
      .filter((m) => m.name.length > 0);
  } catch {
    return [];
  }
}

/** The letter for what is ticked now, for the preview beside the form. */
export async function previewLetter(formData: FormData): Promise<LetterText | null> {
  const { token, path } = await caller(formData);
  const replyBy = String(formData.get("reply_by") ?? "");
  try {
    const made = await apiFetch<{ letter: LetterText | null }>(`${path}/preview`, {
      method: "POST", token, json: { missing: missingFrom(formData), reply_by: replyBy || null },
    });
    return made.letter;
  } catch {
    return null;
  }
}

/** Sends the email; without an address the officer shares the letter, and it is only saved. */
export async function raiseShortfall(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, path } = await caller(formData);
  const replyBy = String(formData.get("reply_by") ?? "");
  try {
    await apiFetch(path, {
      method: "POST",
      token,
      json: {
        email: String(formData.get("email") ?? "").trim() || null,
        missing: missingFrom(formData),
        reply_by: replyBy || null,
      },
    });
  } catch (err) {
    return failed(err);
  }
  refresh();
  return { ok: true };
}

/** Try a failed email again, to the address as it is typed now. */
export async function resendShortfall(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, path } = await caller(formData);
  const email = String(formData.get("email") ?? "").trim();
  try {
    await apiFetch(`${path}/resend`, { method: "POST", token, json: { email: email || null } });
  } catch (err) {
    return failed(err);
  }
  refresh();
  return { ok: true };
}

/** Close the shortfall: a document named in the email counts as received when a file was
 *  uploaded for it. */
export async function verifyShortfall(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, path } = await caller(formData);
  try {
    await apiFetch(`${path}/verify`, { method: "POST", token });
  } catch (err) {
    return failed(err);
  }
  refresh();
  return { ok: true };
}
