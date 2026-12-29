"use client";

import { useState } from "react";

import type { RequirementRow } from "@/lib/drafts-api";
import { fill } from "@/lib/format";
import { cn } from "@/lib/utils";

import { DraftIcon } from "./icons";
import { wordsOf } from "./setup-names";

export interface RequirementLabels {
  include: string;
  requirement: string;
  documents: string;
  limits: string;
  between: string; // "between {min} and {max}"
  byYou: string;
  remove: string;
  addTitle: string;
  addHint: string;
  newTitle: string;
  newDocument: string;
  newDocumentHint: string;
  newNote: string;
  add: string;
  count: string; // "{n} of {total} will be asked"
}

type Row = RequirementRow & { on: boolean };

/** Which rows and limits are out of range, by the row's code. */
const outOfRange = (row: Row) =>
  Object.entries(row.limits ?? {}).filter(([param, [min, max]]) => {
    const raw = row.params[param];
    if (raw === undefined) return false;
    const n = Number(raw);
    return raw === "" || !Number.isFinite(n) || n < min || n > max;
  });

/** The row the backend's message is about: it names the code or the title, or else the one row that is out of range. */
function rowOfMessage(message: string | null, rows: Row[]): string | null {
  if (!message) return null;
  const text = message.toLowerCase();
  const codes = message.split(/[^\p{L}\d_-]+/u);
  const named = rows.find((r) => codes.includes(r.code)) ?? rows.find((r) => text.includes(r.title.toLowerCase()));
  if (named) return named.code;
  const wrong = rows.filter((r) => r.on && outOfRange(r).length > 0);
  return wrong.length === 1 ? wrong[0].code : null;
}

/**
 * The documents and criteria asked of the bidders. The backend lists the usual ones for the
 * kinds of work; the officer ticks, changes a limit, or adds one. The usual ones can only be
 * unticked, not deleted. Travels as one JSON list, like the items of work.
 */
export function RequirementsTable({
  name,
  help,
  initial,
  error,
  labels,
  docTypes,
  paramNames,
}: {
  name: string;
  help: string | null;
  initial: RequirementRow[];
  error: string | null;
  labels: RequirementLabels;
  docTypes: Record<string, string>;
  paramNames: Record<string, string>;
}) {
  const [rows, setRows] = useState<Row[]>(() => initial.map((r) => ({ ...r, on: r.included !== false })));
  // A backend that doesn't know "included" takes a row's presence for it: an unticked row is then left out
  const [flagged] = useState(() => initial.some((r) => r.included !== undefined));
  const toSend = (list: Row[]) =>
    JSON.stringify(
      list
        .filter((r) => flagged || r.on)
        .map((r) => ({ code: r.code, title: r.title, check: r.check, documents: r.documents, params: r.params, custom: r.custom, ...(flagged ? { included: r.on } : {}) })),
    );
  const [was] = useState(() => toSend(rows));
  const [draft, setDraft] = useState({ title: "", document: "", note: "" });
  const bad = rowOfMessage(error, rows);

  const change = (code: string, next: Partial<Row>) => setRows((rs) => rs.map((r) => (r.code === code ? { ...r, ...next } : r)));

  function add() {
    if (!draft.title.trim()) return;
    let n = 1;
    while (rows.some((r) => r.code === `U${n}`)) n += 1;
    const documents = draft.document.split(",").map((d) => d.trim()).filter(Boolean);
    const params: Row["params"] = draft.note.trim() ? { note: draft.note.trim() } : {};
    setRows([...rows, { code: `U${n}`, title: draft.title.trim(), check: null, documents, params, custom: true, on: true }]);
    setDraft({ title: "", document: "", note: "" });
  }
  const box = (key: keyof typeof draft, max: number) => ({
    value: draft[key],
    maxLength: max,
    onChange: (e: { target: { value: string } }) => setDraft((d) => ({ ...d, [key]: e.target.value })),
    onKeyDown: (e: { key: string; preventDefault: () => void }) => {
      if (e.key !== "Enter") return;
      e.preventDefault(); // Enter adds the row, it doesn't leave the step
      add();
    },
    suppressHydrationWarning: true,
    className: "pk-input",
  });

  return (
    <div id={`field-${name}`} className="dr-full flex scroll-mt-4 flex-col gap-3.5 pt-3">
      <input type="hidden" name={`f:${name}`} value={toSend(rows)} />
      <input type="hidden" name={`was:${name}`} value={was} />
      <input type="hidden" name={`json:${name}`} value="1" />
      {help && <p className="pk-hint">{help}</p>}
      {error && !bad && (
        <p role="alert" className="pk-note pk-note-red">
          <DraftIcon name="warning" /> {error}
        </p>
      )}
      <p role="status" className="text-[0.8125rem] font-semibold text-muted-foreground">
        {fill(labels.count, { n: rows.filter((r) => r.on).length, total: rows.length })}
      </p>
      <div className="overflow-x-auto rounded-[0.75rem] border border-border" tabIndex={0} role="region" aria-label={labels.requirement}>
        <table className="pk-table min-w-[35rem]">
          <thead>
            <tr>
              <th scope="col" className="w-[4.5rem]">{labels.include}</th>
              <th scope="col" className="w-[31%]">{labels.requirement}</th>
              <th scope="col">{labels.documents}</th>
              <th scope="col" className="w-[27%]">{labels.limits}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const wrong = outOfRange(r).map(([param]) => param);
              return (
                <tr key={r.code} className={cn(!r.on && "dr-unticked")}>
                  <td>
                    <input
                      suppressHydrationWarning
                      type="checkbox"
                      checked={r.on}
                      onChange={(e) => change(r.code, { on: e.target.checked })}
                      aria-label={`${labels.include}: ${r.title}`}
                      className="size-[1.125rem] accent-primary"
                    />
                  </td>
                  <td>
                    <b className="font-semibold break-words">{r.title}</b>
                    {r.custom && (
                      <span className="mt-1.5 flex flex-wrap items-center gap-2">
                        <span className="pk-chip pk-gold">{labels.byYou}</span>
                        <button
                          type="button"
                          onClick={() => setRows((rs) => rs.filter((x) => x.code !== r.code))}
                          aria-label={`${labels.remove}: ${r.title}`}
                          className="cursor-pointer text-[0.75rem] font-semibold text-danger underline"
                        >
                          {labels.remove}
                        </button>
                      </span>
                    )}
                    {bad === r.code && (
                      <span role="alert" className="pk-hint dr-hintBad mt-1.5">
                        <DraftIcon name="warning" size={0.875} /> {error}
                      </span>
                    )}
                  </td>
                  <td>
                    <span className="flex flex-wrap gap-1.5">
                      {r.documents.length === 0 && "–"}
                      {r.documents.map((d) => (
                        <span key={d} className="dr-docChip">{docTypes[d] ?? (/^[a-z\d_]+$/.test(d) ? wordsOf(d) : d)}</span>
                      ))}
                    </span>
                  </td>
                  <td>
                    <span className="flex flex-col gap-2">
                      {Object.keys(r.params).length === 0 && "–"}
                      {Object.entries(r.params).map(([param, value]) => {
                        if (r.custom && param === "note") return <span key={param} className="text-muted-foreground">{value}</span>;
                        if (param === "percent_of") {
                          return (
                            <label key={param} className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[0.75rem]">
                              <span className="basis-full text-muted-foreground">{paramNames[param]}</span>
                              <select
                                suppressHydrationWarning
                                value={value}
                                disabled={!r.on}
                                onChange={(e) => change(r.code, { params: { ...r.params, [param]: e.target.value } })}
                                className="pk-input h-9"
                              >
                                {["estimated_cost", "yearly_value"].map((v) => <option key={v} value={v}>{paramNames[v] ?? v}</option>)}
                              </select>
                            </label>
                          );
                        }
                        const limit = r.limits?.[param];
                        const number = typeof (initial.find((x) => x.code === r.code)?.params[param] ?? value) === "number";
                        return (
                          <label key={param} className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[0.75rem]">
                            <span className="basis-full text-muted-foreground">{paramNames[param] ?? wordsOf(param)}</span>
                            <input
                              suppressHydrationWarning
                              value={value}
                              disabled={!r.on}
                              inputMode={number ? "decimal" : undefined}
                              autoComplete="off"
                              aria-invalid={wrong.includes(param) || undefined}
                              onChange={(e) => {
                                const typed = e.target.value;
                                // A number stays a number, unless what is typed isn't one (yet): "4." or ""
                                const next = number && typed.trim() !== "" && String(Number(typed)) === typed ? Number(typed) : typed;
                                change(r.code, { params: { ...r.params, [param]: next } });
                              }}
                              className={cn("pk-input h-9", number ? "w-[6.5rem] font-mono" : "w-full")}
                            />
                            {limit && (
                              <span className={cn("pk-hint", wrong.includes(param) && "font-semibold text-danger")}>{fill(labels.between, { min: limit[0], max: limit[1] })}</span>
                            )}
                          </label>
                        );
                      })}
                    </span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <fieldset className="dr-subWork mb-3 gap-3">
        <legend className="sr-only">{labels.addTitle}</legend>
        <div>
          <h3 aria-hidden>{labels.addTitle}</h3>
          <p className="pk-hint mt-1">{labels.addHint}</p>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="pk-label">
            {labels.newTitle}
            <input {...box("title", 200)} />
          </label>
          <label className="pk-label">
            {labels.newDocument}
            <input {...box("document", 200)} placeholder={labels.newDocumentHint} />
          </label>
          <label className="pk-label sm:col-span-2">
            {labels.newNote}
            <input {...box("note", 300)} />
          </label>
        </div>
        <div>
          <button type="button" onClick={add} disabled={!draft.title.trim()} className="pk-btn2">
            {labels.add}
          </button>
        </div>
      </fieldset>
    </div>
  );
}
