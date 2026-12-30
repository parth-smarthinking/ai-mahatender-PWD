"use client";

import { useState } from "react";

import { ITEM_KEYS, itemAmount, itemsTotal, formatPaise, rowOfError, type ItemColumn, type ItemRow } from "@/lib/draft-items";
import { fill, formatINR } from "@/lib/format";
import { cn } from "@/lib/utils";

import { DraftIcon } from "./icons";
import { ItemsUpload, type ItemsUploadLabels } from "./items-upload";

export interface ItemsLabels {
  item: string; // "Item {n}"
  add: string;
  remove: string;
  moveUp: string;
  moveDown: string;
  amount: string;
  total: string;
  putToTender: string; // "Amount put to tender = total rounded to the rupee: {amount}"
  spec: string;
  calcNote: string;
  upload: ItemsUploadLabels;
}

type Row = Record<(typeof ITEM_KEYS)[number], string> & { key: number };

/** A new row's React key: one more than the largest so far (keys stay stable when rows move). */
const nextKey = (rows: Row[]) => Math.max(-1, ...rows.map((r) => r.key)) + 1;

const blank = (key: number): Row => ({ key, description: "", quantity: "", unit: "", rate: "", spec_code: "", specification: "" });

const toRow = (r: ItemRow, key: number): Row => ({
  key,
  description: r.description ?? "",
  quantity: String(r.quantity ?? ""),
  unit: r.unit ?? "",
  rate: String(r.rate ?? ""),
  spec_code: r.spec_code ?? "",
  specification: r.specification ?? "",
});

/** Rows as the backend wants them: trimmed strings, empty optional boxes as null, trailing blank rows left out. */
function toSend(rows: Omit<Row, "key">[]): ItemRow[] {
  const out = rows.map((r) => ({
    description: r.description.trim(),
    quantity: r.quantity.trim().replace(/,/g, ""),
    unit: r.unit.trim(),
    rate: r.rate.trim().replace(/,/g, ""),
    spec_code: r.spec_code.trim() || null,
    specification: r.specification.trim() || null,
  }));
  while (out.length && ITEM_KEYS.every((k) => !out[out.length - 1][k])) out.pop();
  return out;
}

/**
 * Schedule B: one block per item (works on a phone, unlike a 6-column table), with the amount of
 * each and the running total. The whole list travels in ONE hidden input as JSON ("f:items"),
 * next to the list as loaded ("was:items"), and "json:items" tells the Server Action to send it
 * as a list, not as text. The amounts here are a preview; the backend recalculates them.
 * With `onRows` the table is one of several (a sub-work): its rows go to the parent, which
 * sends them all and shows the grand total.
 */
export function ItemsTable({
  name,
  help,
  initial,
  columns,
  error,
  labels,
  onRows,
}: {
  name: string;
  help: string | null;
  initial: ItemRow[];
  columns: ItemColumn[];
  error: string | null;
  labels: ItemsLabels;
  onRows?: (rows: ItemRow[]) => void;
}) {
  const [rows, setAll] = useState<Row[]>(() => {
    const loaded = initial.map(toRow);
    return loaded.length ? loaded : [blank(0)];
  });
  const [was] = useState(() => JSON.stringify(toSend(rows)));
  const col = (n: string) => columns.find((c) => c.name === n);
  const badRow = rowOfError(error);
  const { total, rounded } = itemsTotal(rows);

  const setRows = (change: (rows: Row[]) => Row[]) => {
    const next = change(rows);
    setAll(next);
    onRows?.(toSend(next));
  };
  const set = (key: number, field: keyof Row, value: string) =>
    setRows((rs) => rs.map((r) => (r.key === key ? { ...r, [field]: value } : r)));
  const move = (i: number, by: -1 | 1) =>
    setRows((rs) => {
      const copy = [...rs];
      [copy[i], copy[i + by]] = [copy[i + by], copy[i]];
      return copy;
    });
  /** Items read from an Excel file: instead of the rows, or after them (blank rows at the end go). */
  const putIn = (read: ItemRow[], replace: boolean) =>
    setRows((rs) => {
      const first = nextKey(rs);
      return [...(replace ? [] : rs.slice(0, toSend(rs).length)), ...read.map((r, i) => toRow(r, first + i))];
    });
  const box = (r: Row, field: (typeof ITEM_KEYS)[number]) => ({
    value: r[field],
    maxLength: col(field)?.max_length ?? undefined,
    placeholder: col(field)?.example ?? undefined,
    onChange: (e: { target: { value: string } }) => set(r.key, field, e.target.value),
    suppressHydrationWarning: true,
    className: "pk-input",
  });
  const nameOf = (field: string) => col(field)?.label ?? field;

  return (
    <div id={`field-${name}`} className="dr-full flex scroll-mt-4 flex-col gap-1">
      {!onRows && (
        <>
          <input type="hidden" name={`f:${name}`} value={JSON.stringify(toSend(rows))} />
          <input type="hidden" name={`was:${name}`} value={was} />
          <input type="hidden" name={`json:${name}`} value="1" />
        </>
      )}

      {help && <p className="pk-hint pt-2">{help}</p>}
      {error && (
        <p role="alert" className="pk-note pk-note-red mt-2">
          <DraftIcon name="warning" /> {error}
        </p>
      )}

      <ItemsUpload count={toSend(rows).length} onRows={putIn} labels={labels.upload} />

      {rows.map((r, i) => {
        const n = i + 1;
        const item = fill(labels.item, { n });
        const amount = itemAmount(r);
        return (
          <fieldset key={r.key} className="dr-field">
            <legend className="sr-only">{item}</legend>
            <div className="dr-fieldName">
              <span className={cn("flex-1", badRow === n && "text-danger")} aria-hidden>
                {item}
              </span>
              <button type="button" disabled={i === 0} onClick={() => move(i, -1)} aria-label={`${labels.moveUp}: ${item}`} className="pk-btn2 dr-low px-3 text-[0.75rem]">
                {labels.moveUp}
              </button>
              <button type="button" disabled={n === rows.length} onClick={() => move(i, 1)} aria-label={`${labels.moveDown}: ${item}`} className="pk-btn2 dr-low px-3 text-[0.75rem]">
                {labels.moveDown}
              </button>
              <button
                type="button"
                onClick={() => setRows((rs) => (rs.length > 1 ? rs.filter((x) => x.key !== r.key) : [blank(nextKey(rs))]))}
                aria-label={`${labels.remove}: ${item}`}
                className="pk-btn2 dr-low px-3 text-[0.75rem] text-danger"
              >
                {labels.remove}
              </button>
            </div>
            <label className="pk-label">
              {nameOf("description")}
              <textarea rows={2} {...box(r, "description")} />
            </label>
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              {(["quantity", "unit", "rate"] as const).map((field) => (
                <label key={field} className="pk-label">
                  {nameOf(field)}
                  <input {...box(r, field)} inputMode={field === "unit" ? "text" : "decimal"} autoComplete="off" />
                </label>
              ))}
              <div className="pk-label">
                {labels.amount}
                <b className="flex h-11 items-center font-mono text-[0.9375rem]">{amount === null ? "–" : formatPaise(amount)}</b>
              </div>
            </div>
            <details open={!!(r.spec_code || r.specification)}>
              <summary className="cursor-pointer text-[0.8125rem] font-semibold text-primary">{labels.spec}</summary>
              <div className="flex flex-col gap-3 pt-3">
                <label className="pk-label">
                  {nameOf("spec_code")}
                  <input {...box(r, "spec_code")} />
                </label>
                <label className="pk-label">
                  {nameOf("specification")}
                  <textarea rows={4} {...box(r, "specification")} />
                </label>
              </div>
            </details>
          </fieldset>
        );
      })}

      <div>
        <button type="button" onClick={() => setRows((rs) => [...rs, blank(nextKey(rs))])} className="pk-btn2 my-3">
          {labels.add}
        </button>
      </div>
      <dl aria-live="polite" className="pk-note pk-note-mute mb-2 flex-col gap-1.5">
        <div className="flex w-full flex-wrap justify-between gap-2">
          <dt>{labels.total}</dt>
          <dd className="font-mono font-bold">{formatPaise(total)}</dd>
        </div>
        {!onRows && (
          <>
            <div className="flex w-full flex-wrap justify-between gap-2">
              <dt>{labels.putToTender}</dt>
              <dd className="font-mono font-bold">{formatINR(rounded)}</dd>
            </div>
            <dd className="pk-hint">{labels.calcNote}</dd>
          </>
        )}
      </dl>
    </div>
  );
}
