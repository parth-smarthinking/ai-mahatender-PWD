"use server";

import { refresh } from "next/cache";
import { redirect } from "next/navigation";

import { isLocale, type Locale } from "@/i18n/config";

import { ApiError, apiFetch } from "./api";
import { getToken, requireUser, type Role, type SessionUser } from "./auth";
import type { Draft, FieldValue, Version, VersionCheck } from "./drafts-api";
import type { ActionState } from "./evaluation-actions";
import { isUuid } from "./tenders-api";
import { listDepartments } from "./users";

/*
  Buttons and forms of "Create tender with AI" (feature D). Each runs on the Next.js server
  and calls FastAPI with the officer's token; the backend checks the role and department
  again on every call.
*/

const OFFICERS: Role[] = ["admin", "tender_officer"];
// Making the documents takes about 10 s; the backend itself gives up on one after 2 minutes
const MAKE_WAIT_MS = 180_000;
const AI_WAIT_MS = 60_000; // the AI takes 10-20 s to read the text; leave room for a slow day

export type DraftState = ActionState & {
  aiOff?: boolean; // 409 on create/read: the AI is switched off, the officer can still use the form
  field?: string; // the field a generate error is about ("doesn't fit its space: shorten it")
  noOffice?: boolean; // an administrator without a division: a draft belongs to a division
  dropped?: string[]; // names of the answers that went away with a kind of work
  checks?: VersionCheck[]; // what was found in an uploaded Word file
};

async function officer(formData: FormData): Promise<{ user: SessionUser; token?: string; locale: Locale }> {
  const lang = String(formData.get("locale") ?? "en");
  const locale = isLocale(lang) ? lang : "en";
  const user = await requireUser(OFFICERS, locale);
  return { user, token: await getToken(), locale };
}

function failed(err: unknown, values?: Record<string, string>): DraftState {
  if (err instanceof ApiError) {
    if (err.status === 422 || err.status === 400) return { error: "invalid", detail: err.detail, values };
    if (err.status === 409 || err.status === 404) return { error: "conflict", detail: err.detail, values };
    // Something the backend needs is missing or busy (LibreOffice, storage): it says what
    if (err.status === 503) return { error: "conflict", detail: err.detail, values };
    if (err.status === 403 || err.status === 401) return { error: "forbidden", values };
  }
  return { error: "offline", values };
}

const text = (formData: FormData, key: string) => String(formData.get(key) ?? "").trim();

/**
 * Start a draft, from a setup (division, office, kinds of work) or, on an older backend, from a
 * template. With text, the AI reads it straight away; without, the officer fills the form by hand. 409 = the AI is off: we keep the text and offer "start without AI".
 */
export async function createDraft(_prev: DraftState, formData: FormData): Promise<DraftState> {
  const { user, token, locale } = await officer(formData);
  const values = { text: text(formData, "text"), template_key: text(formData, "template_key") };
  const withAi = formData.get("mode") !== "manual" && values.text !== "";
  const setup = readSetup(formData);
  if (!values.template_key && (!setup.office || setup.work_types.length === 0)) return { error: "invalid", values };
  let draft: Draft;
  try {
    // An administrator may have no division of their own: the draft goes to the only one there is
    let office: string | undefined;
    if (user.role === "admin" && !user.departmentId) {
      const offices = await listDepartments();
      if (offices.length !== 1) return { noOffice: true, values };
      office = offices[0].id;
    }
    draft = await apiFetch<Draft>("/tender-drafts", {
      method: "POST",
      token,
      json: { ...(values.template_key ? { template_key: values.template_key } : setup), department_id: office, ...(withAi ? { text: values.text } : {}) },
      timeoutMs: AI_WAIT_MS,
    });
  } catch (err) {
    if (err instanceof ApiError && err.status === 409 && withAi) return { aiOff: true, values };
    return failed(err, values);
  }
  // Both ways continue in the form in steps: from the text, the AI has already filled some boxes
  redirect(`/${locale}/officer/drafts/${draft.id}/form?step=1`);
}

const readSetup = (formData: FormData) => ({
  division: text(formData, "division"),
  dtp_format: text(formData, "dtp_format"),
  office: text(formData, "office"),
  work_types: formData.getAll("work_types").map(String),
});

/** Change the office or the kinds of work. Only before the first version: after it, the backend answers 409. */
export async function updateDraftSetup(_prev: DraftState, formData: FormData): Promise<DraftState> {
  const { token } = await officer(formData);
  const { office, work_types } = readSetup(formData);
  let saved: Draft & { dropped_fields?: string[] };
  try {
    saved = await apiFetch(`/tender-drafts/${text(formData, "draft_id")}/setup`, {
      method: "PATCH",
      token,
      json: { revision: Number(formData.get("revision")), office, work_types },
    });
  } catch (err) {
    return failed(err);
  }
  refresh();
  return { ok: true, dropped: saved.dropped_fields ?? [] };
}

/**
 * Save the form. Each input is "f:<name>", with the value as loaded in "was:<name>"; only
 * changed fields are sent (an empty box clears the value). "revision" is the draft revision
 * the page was loaded at: if someone else saved in between, the backend answers 409.
 */
export async function saveDraftFields(_prev: DraftState, formData: FormData): Promise<DraftState> {
  const { token } = await officer(formData);
  const { typed, changed } = readFields(formData);
  if (Object.keys(changed).length === 0) return { ok: true, values: typed };
  try {
    await patchFields(formData, changed, token);
  } catch (err) {
    return failed(err, typed);
  }
  refresh();
  return { ok: true };
}

/** The boxes of a form ("f:<name>") and which of them differ from the loaded value ("was:<name>"). */
function readFields(formData: FormData) {
  const typed: Record<string, string> = {};
  const changed: Record<string, FieldInput> = {};
  for (const [key, raw] of formData.entries()) {
    if (!key.startsWith("f:")) continue;
    const name = key.slice(2);
    const value = String(raw).trim();
    typed[name] = value;
    if (value === String(formData.get(`was:${name}`) ?? "")) continue;
    // "json:<name>" marks a table (items of work, bidder documents): send the rows, not the text
    changed[name] = formData.get(`json:${name}`) ? (JSON.parse(value) as FieldInput) : value === "" ? null : value;
  }
  return { typed, changed };
}

type FieldInput = FieldValue["value"];

const patchFields = (formData: FormData, values: Record<string, FieldInput>, token?: string) =>
  apiFetch<Draft>(`/tender-drafts/${text(formData, "draft_id")}/fields`, {
    method: "PATCH",
    token,
    json: { values, revision: Number(formData.get("revision")) },
  });

/**
 * One step of the form in steps: save only this step's boxes, then
 * - "back": go to the step before, whatever the values (going back is always allowed);
 * - "next": go on only if none of this step's fields has an error. Otherwise reload this step
 *   with &check=1, which shows every error of the step, "Missing" included;
 * - "stay", or "reset" with the name of a calculated value to go back to: save and stay here.
 * The backend checks the rules that span steps (EMD below the cost, bid end after bid start)
 * and files the error under the field to fix, which may sit on an earlier step: the stepper
 * marks that step, and the review lists it with a link back.
 */
export async function saveDraftStep(_prev: DraftState, formData: FormData): Promise<DraftState> {
  const { token, locale } = await officer(formData);
  const id = text(formData, "draft_id");
  const step = Number(formData.get("step"));
  const { typed, changed } = readFields(formData);
  const reset = text(formData, "reset");
  if (reset) changed[reset] = null;
  let draft: Draft;
  try {
    draft =
      Object.keys(changed).length > 0
        ? await patchFields(formData, changed, token)
        : await apiFetch<Draft>(`/tender-drafts/${id}`, { token });
  } catch (err) {
    return failed(err, typed);
  }
  if (reset || formData.get("go") === "stay") {
    refresh();
    return { ok: true };
  }
  const base = `/${locale}/officer/drafts/${id}/form`;
  if (formData.get("go") === "back") redirect(`${base}?step=${Math.max(1, step - 1)}`);
  if (Object.keys(typed).some((name) => draft.errors[name])) redirect(`${base}?step=${step}&check=1`);
  redirect(`${base}?step=${step + 1}`);
}

/** Settle a conflict: keep the officer's value or take the text's. Sending the chosen value settles it. */
export async function chooseDraftValue(_prev: DraftState, formData: FormData): Promise<DraftState> {
  const { token } = await officer(formData);
  try {
    await patchFields(formData, { [text(formData, "field")]: String(formData.get("value") ?? "") }, token);
  } catch (err) {
    return failed(err);
  }
  refresh();
  return { ok: true };
}

/** Make the three documents from the current values, then show the new version. */
export async function generateDraft(_prev: DraftState, formData: FormData): Promise<DraftState> {
  const { token, locale } = await officer(formData);
  const id = text(formData, "draft_id");
  let version: Version;
  try {
    version = await apiFetch<Version>(`/tender-drafts/${id}/generate?word_first=true`, { method: "POST", token, timeoutMs: MAKE_WAIT_MS });
  } catch (err) {
    // 422 has a structured detail: {message, errors, conflicts} or {field, message}
    if (err instanceof ApiError && err.status === 422) {
      try {
        const d = JSON.parse(err.detail) as { message?: string; field?: string };
        return { error: "invalid", detail: d.message ?? err.detail, field: d.field };
      } catch {
        /* plain text detail */
      }
    }
    return failed(err);
  }
  // First the Word files, for the officer to change; without the Word editor, the finished documents
  redirect(`/${locale}/officer/drafts/${id}${version.word ? "/edit" : ""}?v=${version.number}`);
}

export interface EditorKey {
  url: string;
  token: string;
  ttl: number;
}

/** Where to show the Word editor for one document of a version, with a key for that document only. */
export async function openEditor(draftId: string, version: number, doc: "dtp" | "notice", locale: Locale): Promise<DraftState & { key?: EditorKey }> {
  await requireUser(OFFICERS, isLocale(locale) ? locale : "en");
  if (!isUuid(draftId) || !Number.isInteger(version) || !["dtp", "notice"].includes(doc)) return { error: "invalid" };
  try {
    const found = await apiFetch<{ url: string; access_token: string; access_token_ttl: number }>(
      `/tender-drafts/${draftId}/versions/${version}/editor/${doc}?language=${locale === "mr" ? "mr" : "en"}`,
      { method: "POST", token: await getToken() },
    );
    return { ok: true, key: { url: found.url, token: found.access_token, ttl: found.access_token_ttl } };
  } catch (err) {
    return failed(err);
  }
}

/** Make the PDFs of the Word files as they are now, then show them with what was changed. */
export async function makePdf(_prev: DraftState, formData: FormData): Promise<DraftState> {
  const { token, locale } = await officer(formData);
  const id = text(formData, "draft_id");
  const n = Number(formData.get("version"));
  try {
    await apiFetch(`/tender-drafts/${id}/versions/${n}/pdf`, { method: "POST", token, timeoutMs: MAKE_WAIT_MS });
  } catch (err) {
    return failed(err);
  }
  redirect(`/${locale}/officer/drafts/${id}?v=${n}&doc=${text(formData, "doc") === "notice" ? "notice" : "dtp"}`);
}

/** Approve a version (only the current one). After this the final files can be downloaded. */
export async function approveDraftVersion(_prev: DraftState, formData: FormData): Promise<DraftState> {
  const { token } = await officer(formData);
  try {
    await apiFetch(`/tender-drafts/${text(formData, "draft_id")}/versions/${Number(formData.get("version"))}/approve`, {
      method: "POST",
      token,
      json: { confirm: true, accept_changes: formData.get("accept_changes") === "on" },
      timeoutMs: MAKE_WAIT_MS, // the final files are made without the draft mark
    });
  } catch (err) {
    return failed(err);
  }
  refresh();
  return { ok: true };
}

/** Check a Word file the officer edited after downloading it, before it goes to Mahatenders. Nothing is stored. */
export async function checkFinalWord(_prev: DraftState, formData: FormData): Promise<DraftState> {
  const { token } = await officer(formData);
  const file = formData.get("file");
  if (!(file instanceof File) || file.size === 0) return { error: "invalid" };
  const multipart = new FormData();
  multipart.set("file", file, file.name);
  try {
    const { checks } = await apiFetch<{ checks: VersionCheck[] }>(`/tender-drafts/${text(formData, "draft_id")}/check-upload`, {
      method: "POST",
      token,
      multipart,
      timeoutMs: MAKE_WAIT_MS, // the backend turns the file into pages first
    });
    return { ok: true, checks };
  } catch (err) {
    return failed(err);
  }
}
