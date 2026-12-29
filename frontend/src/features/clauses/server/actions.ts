"use server";

import { refresh } from "next/cache";
import { redirect } from "next/navigation";

import { isLocale } from "@/i18n/config";
import { ApiError, apiFetch } from "@/lib/api";
import { getToken, requireUser } from "@/lib/auth";
import type { ActionState } from "@/lib/evaluation-actions";

import type { Clause } from "./queries";

/* Edit the clauses, and try which ones a combination of works prints. Administrators only. */

export type ClauseField = "title" | "section" | "sort_order" | "text" | "labels";
export type ClauseState = ActionState & { fields?: Partial<Record<ClauseField, string>> }; // what is wrong with a box
export type PreviewState = ActionState & { clauses?: Clause[] };

async function admin(formData: FormData) {
  const lang = String(formData.get("locale") ?? "en");
  const locale = isLocale(lang) ? lang : "en";
  await requireUser(["admin"], locale);
  return { token: await getToken(), locale };
}

const FIELDS: ClauseField[] = ["title", "section", "sort_order", "text", "labels"];

/**
 * Put the backend's message at the box it is about. It says so itself ({field, message}, or
 * FastAPI's list of {loc, msg}), or else its words tell: a blank is in the text, a label is a
 * kind of work.
 */
function fieldErrors(detail: string): ClauseState["fields"] {
  const out: ClauseState["fields"] = {};
  const put = (field: unknown, message: unknown) => {
    const known = FIELDS.find((f) => f === field);
    if (known) out[known] = String(message);
  };
  try {
    const d = JSON.parse(detail) as unknown;
    if (Array.isArray(d)) for (const e of d as { loc?: unknown[]; msg?: string }[]) put(e.loc?.find((l) => FIELDS.some((f) => f === l)), e.msg);
    else if (d && typeof d === "object" && "field" in d && "message" in d) put(d.field, d.message);
  } catch {
    if (/\bblank/i.test(detail)) out.text = detail;
    else if (/\blabel|work.?type/i.test(detail)) out.labels = detail;
  }
  return out;
}

function failed(err: unknown): ClauseState {
  if (err instanceof ApiError) {
    if (err.status === 422 || err.status === 400) {
      const fields = fieldErrors(err.detail);
      return { error: "invalid", fields, detail: Object.keys(fields ?? {}).length ? undefined : err.detail };
    }
    if (err.status === 409 || err.status === 404) return { error: "conflict", detail: err.detail };
    if (err.status === 403 || err.status === 401) return { error: "forbidden" };
  }
  return { error: "offline" };
}

/** Add a clause (no id), or save what changed in one ("was" is the clause as it was loaded). */
export async function saveClause(_prev: ClauseState, formData: FormData): Promise<ClauseState> {
  const { token, locale } = await admin(formData);
  const get = (key: string) => String(formData.get(key) ?? "");
  const order = get("sort_order").trim();
  if (!/^\d+$/.test(order)) return { error: "invalid", fields: { sort_order: get("order_message") } };
  const values = {
    title: get("title").trim(),
    section: get("section").trim(),
    sort_order: Number(order),
    text: get("text").replaceAll("\r\n", "\n"), // a form sends Windows line ends
    labels: formData.getAll("labels").map(String),
    locked: formData.has("locked"),
    match_all: formData.has("match_all"),
    active: formData.has("active"),
  };
  const id = get("id");
  if (id) {
    const was = JSON.parse(get("was")) as Record<string, unknown>;
    const changed = Object.fromEntries(Object.entries(values).filter(([key, v]) => JSON.stringify(v) !== JSON.stringify(was[key])));
    if (Object.keys(changed).length === 0) return { ok: true };
    try {
      await apiFetch(`/clauses/${encodeURIComponent(id)}`, { method: "PATCH", token, json: changed });
    } catch (err) {
      return failed(err);
    }
    refresh();
    return { ok: true };
  }
  let made: Clause;
  try {
    made = await apiFetch<Clause>("/clauses", { method: "POST", token, json: { division: get("division"), format: get("format"), ...values } });
  } catch (err) {
    return failed(err);
  }
  redirect(`/${locale}/officer/clauses?${new URLSearchParams({ division: made.division, format: made.format, clause: made.id })}`);
}

/** Which clauses a tender with these kinds of work would print. */
export async function previewClauses(_prev: PreviewState, formData: FormData): Promise<PreviewState> {
  const { token } = await admin(formData);
  try {
    const clauses = await apiFetch<Clause[]>("/clauses/preview", {
      method: "POST",
      token,
      json: { division: String(formData.get("division")), format: String(formData.get("format")), work_types: formData.getAll("work_types").map(String) },
    });
    return { ok: true, clauses };
  } catch (err) {
    return failed(err);
  }
}
