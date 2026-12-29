"use client";

import { useState } from "react";

import { formatPaise, itemsTotal, type ItemColumn, type ItemRow, type SubItems } from "@/lib/draft-items";
import { fill, formatINR } from "@/lib/format";

import { DraftIcon } from "./icons";
import { ItemsTable, type ItemsLabels } from "./items-table";

export interface SubWorkLabels {
  heading: string; // "Sub-Work {n}: {work}"
  subtotal: string;
  grandTotal: string;
}

export interface SubWorkItems {
  key: string; // the kind of work
  title: string;
  rows: ItemRow[];
}

/** Which sub-work the backend's message is about ("Sub-Work 2: Item 1: ...", or its name), as an index; -1 when it doesn't say. */
function workOfError(message: string | null, works: SubWorkItems[]): number {
  if (!message) return -1;
  const n = /\bsub-?work (\d+)/i.exec(message)?.[1];
  if (n) return Number(n) <= works.length ? Number(n) - 1 : -1;
  const words = ` ${message.replace(/[^\p{L}\p{M}\d_]+/gu, " ")} `;
  return works.findIndex((w) => [w.title, w.key].some((name) => words.includes(` ${name.replace(/[^\p{L}\p{M}\d_]+/gu, " ").trim()} `)));
}

/**
 * Schedule B of a tender with several kinds of work: one table of items for each, in the order
 * of the setup, with its subtotal, and the grand total. All of it travels as one JSON object
 * ({ ei: [rows], cctv: [rows] }). The sums are a preview; the backend's are the official ones.
 */
export function ItemsBySubWork({
  name,
  help,
  works,
  columns,
  error,
  labels,
  items,
}: {
  name: string;
  help: string | null;
  works: SubWorkItems[];
  columns: ItemColumn[];
  error: string | null;
  labels: SubWorkLabels;
  items: ItemsLabels;
}) {
  const [value, setValue] = useState<SubItems>(() => Object.fromEntries(works.map((w) => [w.key, w.rows])));
  const [was] = useState(() => JSON.stringify(value));
  const bad = workOfError(error, works);
  const { total, rounded } = itemsTotal(Object.values(value).flat());

  return (
    <div id={`field-${name}`} className="dr-full flex scroll-mt-4 flex-col gap-5 pt-3.5">
      <input type="hidden" name={`f:${name}`} value={JSON.stringify(value)} />
      <input type="hidden" name={`was:${name}`} value={was} />
      <input type="hidden" name={`json:${name}`} value="1" />
      {help && <p className="pk-hint">{help}</p>}
      {error && bad < 0 && (
        <p role="alert" className="pk-note pk-note-red">
          <DraftIcon name="warning" /> {error}
        </p>
      )}
      {works.map((w, i) => (
        <section key={w.key} aria-labelledby={`sub-${w.key}`} className="dr-subWork">
          <h3 id={`sub-${w.key}`}>{fill(labels.heading, { n: i + 1, work: w.title })}</h3>
          <ItemsTable
            name={`${name}-${w.key}`}
            help={null}
            initial={w.rows}
            columns={columns}
            error={bad === i ? error : null}
            labels={{ ...items, total: labels.subtotal }}
            onRows={(rows) => setValue((now) => ({ ...now, [w.key]: rows }))}
          />
        </section>
      ))}
      <dl aria-live="polite" className="pk-note pk-note-info mb-2 flex-col gap-1.5">
        <div className="flex w-full flex-wrap justify-between gap-2 text-[0.9375rem] font-bold">
          <dt>{labels.grandTotal}</dt>
          <dd className="font-mono">{formatPaise(total)}</dd>
        </div>
        <div className="flex w-full flex-wrap justify-between gap-2">
          <dt>{items.putToTender}</dt>
          <dd className="font-mono font-bold">{formatINR(rounded)}</dd>
        </div>
        <dd className="pk-hint">{items.calcNote}</dd>
      </dl>
    </div>
  );
}
