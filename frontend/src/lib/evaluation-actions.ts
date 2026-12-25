"use server";

import { refresh } from "next/cache";
import { redirect } from "next/navigation";

import { isLocale } from "@/i18n/config";

import { ApiError, apiFetch } from "./api";
import { getToken, requireUser, type Role } from "./auth";
import { PARAM_KINDS, type ParamKind } from "./evaluation-api";

/*
  Every button and form on the Criteria and Evaluation screens calls one of these Server
  Actions. They run on the Next.js server, send the request to FastAPI with the user's
  token, and return a small state the form shows (error or done). The backend checks the
  role and the rules again: these role checks only give a quicker, clearer message.
*/

const OFFICERS: Role[] = ["admin", "tender_officer"];
const TEXT_KINDS: ParamKind[] = ["text", "class", "yes_no", "base"]; // the others are numbers
const STAFF: Role[] = ["admin", "tender_officer", "evaluator"];

export type ActionState = {
  ok?: boolean;
  error?: "invalid" | "conflict" | "forbidden" | "offline";
  detail?: string; // the backend's own message, e.g. "'one_work_percent' must be between 0 and 100"
  values?: Record<string, string>; // what was typed, shown again after an error
  jobId?: string; // a background job the page now follows (reading criteria from the NIT)
};

async function caller(formData: FormData, roles: Role[]) {
  const lang = String(formData.get("locale") ?? "en");
  await requireUser(roles, isLocale(lang) ? lang : "en");
  return { token: await getToken(), tenderId: String(formData.get("tender_id")) };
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

function clauseFrom(formData: FormData) {
  const document_id = text(formData, "clause_document");
  if (!document_id) return null;
  return { document_id, page: Number(text(formData, "clause_page")),
    reference: text(formData, "clause_reference") };
}

export async function prepareChecklist(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, OFFICERS);
  try {
    await apiFetch(`/tenders/${tenderId}/criteria/prepare`, { method: "POST", token });
  } catch (err) {
    return failed(err);
  }
  refresh();
  return { ok: true };
}

export async function confirmChecklist(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, OFFICERS);
  const lang = text(formData, "locale");
  const closing = text(formData, "closing");
  try {
    await apiFetch(`/tenders/${tenderId}/criteria/confirm`, {
      method: "POST", token, json: { bid_submission_end: closing ? `${closing}:00+05:30` : null },
    });
  } catch (err) {
    return failed(err);
  }
  redirect(`/${isLocale(lang) ? lang : "en"}/officer/tenders/${tenderId}`);
}

// ------------------------------------------------------------------ criteria (step 6)

/** Fill C1..C8 from the department's template. `replace=true` redoes it from scratch. */
export async function applyTemplate(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, OFFICERS);
  const replace = formData.get("replace") === "true";
  try {
    await apiFetch(`/tenders/${tenderId}/criteria/from-template?replace=${replace}`, { method: "POST", token });
  } catch (err) {
    return failed(err);
  }
  refresh();
  return { ok: true };
}

/**
 * Edit one criterion. Parameters arrive as "param:<name>" fields; numbers are sent as
 * numbers (the backend refuses "50" as text for a percentage). Only changed keys are sent:
 * the backend merges them into the existing parameters.
 */
export async function updateCriterion(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, OFFICERS);
  const values: Record<string, string> = {};
  const params: Record<string, string | number | null> = {};
  for (const [key, raw] of formData.entries()) {
    if (!key.startsWith("param:")) continue;
    const name = key.slice(6);
    const value = String(raw).trim();
    values[key] = value;
    if (value === String(formData.get(`was:${name}`) ?? "")) continue;
    const kind = PARAM_KINDS[name] ?? "text";
    params[name] = value === "" ? null :
      TEXT_KINDS.includes(kind) ? value : Number(value);
  }
  values.title = text(formData, "title");
  values.rule_text = text(formData, "rule_text");

  const body: Record<string, unknown> = { title: values.title, rule_text: values.rule_text || null };
  if (formData.has("clause_document")) {
    values.clause_document = text(formData, "clause_document");
    values.clause_page = text(formData, "clause_page");
    values.clause_reference = text(formData, "clause_reference");
    values.mandatory = String(formData.has("mandatory"));
    body.clause = clauseFrom(formData);
    body.mandatory = formData.has("mandatory");
  }
  if (Object.keys(params).length > 0) body.params = params;
  try {
    await apiFetch(`/tenders/${tenderId}/criteria/${text(formData, "criterion_id")}`, { method: "PATCH", token, json: body });
  } catch (err) {
    return failed(err, values);
  }
  refresh();
  return { ok: true };
}

/** A custom criterion the officer judges by hand (no rule): method becomes "manual". */
export async function addCriterion(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, OFFICERS);
  const values = {
    code: text(formData, "code").toUpperCase(),
    title: text(formData, "title"),
    rule_text: text(formData, "rule_text"),
    clause_document: text(formData, "clause_document"),
    clause_page: text(formData, "clause_page"),
    clause_reference: text(formData, "clause_reference"),
    mandatory: String(formData.has("mandatory")),
    required_documents: String(formData.has("required_documents")),
  };
  try {
    await apiFetch(`/tenders/${tenderId}/criteria`, {
      method: "POST",
      token,
      json: {
        code: values.code,
        title: values.title,
        rule_text: values.rule_text || null,
        evidence_doc_types: formData.getAll("evidence").map(String),
        check: formData.has("required_documents") ? "required_documents" : null,
        clause: clauseFrom(formData),
        mandatory: formData.has("mandatory"),
      },
    });
  } catch (err) {
    return failed(err, values);
  }
  refresh();
  return { ok: true };
}

export async function deleteCriterion(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, OFFICERS);
  try {
    await apiFetch(`/tenders/${tenderId}/criteria/${text(formData, "criterion_id")}`, { method: "DELETE", token });
  } catch (err) {
    return failed(err);
  }
  refresh();
  return { ok: true };
}

/**
 * Let the AI read the tender's latest NIT and set the criteria from it (feature A). The
 * backend answers at once with a job id; the page follows the job, which takes 20-40 s.
 * It REPLACES the current criteria, so the button asks the officer to confirm first.
 */
export async function startNitRead(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, OFFICERS);
  try {
    const started = await apiFetch<{ job_id: string }>(`/tenders/${tenderId}/criteria/from-nit`, { method: "POST", token });
    return { ok: true, jobId: started.job_id };
  } catch (err) {
    return failed(err);
  }
}

/** Draft -> published: bidders can now see the tender and check their documents against it. */
export async function publishTender(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, OFFICERS);
  try {
    await apiFetch(`/tenders/${tenderId}/publish`, { method: "POST", token });
  } catch (err) {
    return failed(err);
  }
  refresh();
  return { ok: true };
}

// ------------------------------------------------------------------ evaluation (step 7)

/** Lock the criteria and check every bid against them (start), or check again (rerun). */
export async function runEvaluation(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, OFFICERS);
  const mode = formData.get("mode") === "rerun" ? "rerun" : "start";
  try {
    await apiFetch(`/tenders/${tenderId}/evaluation/${mode}`, { method: "POST", token });
  } catch (err) {
    return failed(err);
  }
  refresh();
  return { ok: true };
}

export async function identifyBid(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, OFFICERS);
  try {
    await apiFetch(`/tenders/${tenderId}/bids/${text(formData, "bid_id")}/official-id`, {
      method: "PUT", token, json: { official_bid_id: text(formData, "official_bid_id") },
    });
  } catch (err) {
    return failed(err);
  }
  refresh();
  return { ok: true };
}

// ------------------------------------------------ one bidder: upload, checklist, results

const AI_WAIT_MS = 60_000; // reading the notice or judging works can take the AI 10-20 s

function bidPage(formData: FormData, step: string) {
  const lang = text(formData, "locale");
  return `/${isLocale(lang) ? lang : "en"}/officer/tenders/${text(formData, "tender_id")}/bids/${text(formData, "bid_id")}?step=${step}`;
}

/** Upload step -> checklist step. The first time, the backend makes the tender's draft. */
export async function openChecklist(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, OFFICERS);
  try {
    await apiFetch(`/tenders/${tenderId}/criteria/prepare`, { method: "POST", token, timeoutMs: AI_WAIT_MS });
  } catch (err) {
    return failed(err);
  }
  redirect(bidPage(formData, "checklist"));
}

/** The AI reads all of the tender's papers in the background; the page follows its progress. */
export async function readRequirements(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, OFFICERS);
  try {
    await apiFetch(`/tenders/${tenderId}/requirements/read`, { method: "POST", token });
  } catch (err) {
    return failed(err);
  }
  refresh();
  return { ok: true };
}

/** Put the suggestions the officer ticked on the checklist. */
export async function addRequirements(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, OFFICERS);
  try {
    await apiFetch(`/tenders/${tenderId}/requirements/add`, {
      method: "POST", token, json: { job_id: text(formData, "job_id"), keys: formData.getAll("key").map(String) },
    });
  } catch (err) {
    return failed(err);
  }
  refresh();
  return { ok: true };
}

/** The officer says what kind of document a file is. */
export async function setDocumentType(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, OFFICERS);
  try {
    await apiFetch(`/tenders/${tenderId}/bids/${text(formData, "bid_id")}/documents/${text(formData, "document_id")}/type`, {
      method: "PUT", token, json: { doc_type: text(formData, "doc_type") },
    });
  } catch (err) {
    return failed(err);
  }
  refresh();
  return { ok: true };
}

/** Remove a bidder from the tender, with all its files and answers. */
export async function deleteBid(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, OFFICERS);
  try {
    await apiFetch(`/tenders/${tenderId}/bids/${text(formData, "bid_id")}`, { method: "DELETE", token });
  } catch (err) {
    return failed(err);
  }
  refresh();
  return { ok: true };
}

/** Remove a bidder's file that was uploaded by mistake. */
export async function deleteBidDocument(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, OFFICERS);
  try {
    await apiFetch(`/tenders/${tenderId}/bids/${text(formData, "bid_id")}/documents/${text(formData, "document_id")}`, { method: "DELETE", token });
  } catch (err) {
    return failed(err);
  }
  refresh();
  return { ok: true };
}

/** Which pages of one uploaded PDF are which document. No parts: it is one document after all. */
export async function saveParts(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, OFFICERS);
  const types = formData.getAll("type").map(String);
  const from = formData.getAll("from").map(Number);
  const to = formData.getAll("to").map(Number);
  try {
    await apiFetch(`/tenders/${tenderId}/bids/${text(formData, "bid_id")}/documents/${text(formData, "document_id")}/parts`, {
      method: "PUT", token,
      json: { parts: types.map((doc_type, i) => ({ doc_type, page_from: from[i], page_to: to[i] })) },
    });
  } catch (err) {
    return failed(err);
  }
  refresh();
  return { ok: true };
}

/** The AI suggests those pages, in the background. */
export async function findParts(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, OFFICERS);
  try {
    await apiFetch(`/tenders/${tenderId}/bids/${text(formData, "bid_id")}/documents/${text(formData, "document_id")}/parts/find`, {
      method: "POST", token,
    });
  } catch (err) {
    return failed(err);
  }
  refresh();
  return { ok: true };
}

/**
 * Confirm the checklist as shown on screen and verify this bidder. Inputs are named
 * "p:<criterion id>:<parameter>"; every check on screen is listed in "item".
 */
export async function confirmAndVerify(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, OFFICERS);
  const items = new Map<string, Record<string, string | number | null>>();
  for (const id of formData.getAll("item")) items.set(String(id), {});
  for (const [key, raw] of formData.entries()) {
    const [prefix, id, name] = key.split(":");
    const params = prefix === "p" ? items.get(id) : undefined;
    if (!params) continue;
    const value = String(raw).trim();
    const kind = PARAM_KINDS[name] ?? "text";
    params[name] = value === "" ? null : TEXT_KINDS.includes(kind) ? value : Number(value);
  }
  try {
    await apiFetch(`/tenders/${tenderId}/bids/${text(formData, "bid_id")}/evaluation/confirm`, {
      method: "POST", token, timeoutMs: AI_WAIT_MS,
      json: {
        bid_submission_end: `${text(formData, "closing")}:00+05:30`,
        items: [...items].map(([id, params]) => ({ id, params })),
      },
    });
  } catch (err) {
    return failed(err);
  }
  redirect(bidPage(formData, "results"));
}

/** Verify again with the checklist already confirmed. */
export async function verifyAgain(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, OFFICERS);
  try {
    await apiFetch(`/tenders/${tenderId}/bids/${text(formData, "bid_id")}/evaluation/run`, {
      method: "POST", token, timeoutMs: AI_WAIT_MS, json: { documents_complete: true },
    });
  } catch (err) {
    return failed(err);
  }
  redirect(bidPage(formData, "results"));
}

const YES_NO = ["qualifying_work", "payment_confirmed", "exemption_verified"];

/** Save the officer's answers ("q:<document id>:<field>"), then verify again. */
export async function answerQuestions(prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, OFFICERS);
  const answers = new Map<string, Record<string, string | boolean>>();
  for (const [key, raw] of formData.entries()) {
    const [prefix, documentId, field] = key.split(":");
    const value = String(raw).trim();
    if (prefix !== "q" || !value) continue;
    const facts = answers.get(documentId) ?? {};
    facts[field] = YES_NO.includes(field) ? value === "true" : field === "paid_at" ? `${value}:00+05:30` : value;
    answers.set(documentId, facts);
  }
  if (answers.size === 0) return { error: "invalid" };
  try {
    for (const [documentId, facts] of answers) {
      await apiFetch(`/tenders/${tenderId}/bids/${text(formData, "bid_id")}/documents/${documentId}/facts`, {
        method: "PUT", token, json: facts,
      });
    }
  } catch (err) {
    return failed(err);
  }
  return verifyAgain(prev, formData);
}

/** The officer's answer for one criterion of one bid. Overriding the system needs a note. */
export async function decideCriterion(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, STAFF);
  const values = { status: text(formData, "status"), note: text(formData, "note") };
  const bidId = text(formData, "bid_id");
  try {
    await apiFetch(`/tenders/${tenderId}/bids/${bidId}/evaluation/${text(formData, "criterion_id")}`, {
      method: "PUT",
      token,
      json: { status: values.status, note: values.note || null },
    });
  } catch (err) {
    return failed(err, values);
  }
  refresh();
  return { ok: true };
}

/** Accept every clear (MET / NOT_MET) system answer not decided yet. UNCLEAR stays open. */
export async function acceptAllClear(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, STAFF);
  try {
    await apiFetch(`/tenders/${tenderId}/bids/${text(formData, "bid_id")}/evaluation/accept-all`, {
      method: "POST",
      token,
      json: {},
    });
  } catch (err) {
    return failed(err);
  }
  refresh();
  return { ok: true };
}

/** Pass the open items of one box together. The backend refuses it if a failed one is among them. */
export async function passTogether(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, STAFF);
  const note = text(formData, "note");
  try {
    await apiFetch(`/tenders/${tenderId}/bids/${text(formData, "bid_id")}/evaluation/pass-together`, {
      method: "POST", token, json: { criteria: formData.getAll("criterion_id").map(String), note: note || null },
    });
  } catch (err) {
    return failed(err, { note });
  }
  refresh();
  return { ok: true };
}

/** Set the bid's result. The backend refuses (409) while any criterion is undecided. */
export async function finalizeBid(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const { token, tenderId } = await caller(formData, OFFICERS);
  try {
    await apiFetch(`/tenders/${tenderId}/bids/${text(formData, "bid_id")}/evaluation/finalize`, { method: "POST", token });
  } catch (err) {
    return failed(err);
  }
  refresh();
  return { ok: true };
}
