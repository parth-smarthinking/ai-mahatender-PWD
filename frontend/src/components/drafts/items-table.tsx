"use client";

import { AlertTriangle, ArrowDown, ArrowUp, Plus, Trash2 } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { ITEM_KEYS, itemAmount, itemsTotal, formatPaise, rowOfError, type ItemColumn, type ItemRow } from "@/lib/draft-items";
import { fill, formatINR } from "@/lib/format";
import { cn } from "@/lib/utils";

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
}

type Row = Record<(typeof ITEM_KEYS)[number], string> & { key: number };

/** A new row's React key: one more than the largest so far (keys stay stable when rows move). */
const nextKey = (rows: Row[]) => Math.max(-1, ...rows.map((r) => r.key)) + 1;

const blank = (key: number): Row => ({ key, description: "", quantity: "", unit: "", rate: "", spec_code: "", specification: "" });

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
 * Schedule B as an editable list: one card per item (works on a phone, unlike a 6-column
 * table), with up/down/remove, the amount of each row and the running total. The whole list
 * travels in ONE hidden input as JSON ("f:items"), next to the list as loaded ("was:items"),
 * and "json:items" tells the Server Action to send it as a list, not as text.
 * The amounts here are a preview; the backend recalculates them.
 */
export function ItemsTable({
  name,
  label,
  help,
  initial,
  columns,
  error,
  labels,
}: {
  name: string;
  label: string;
  help: string | null;
  initial: ItemRow[];
  columns: ItemColumn[];
  error: string | null;
  labels: ItemsLabels;
}) {
  const [rows, setRows] = useState<Row[]>(() => {
    const loaded = initial.map((r, i) => ({
      key: i,
      description: r.description ?? "",
      quantity: String(r.quantity ?? ""),
      unit: r.unit ?? "",
      rate: String(r.rate ?? ""),
      spec_code: r.spec_code ?? "",
      specification: r.specification ?? "",
    }));
    return loaded.length ? loaded : [blank(0)];
  });
  const [was] = useState(() => JSON.stringify(toSend(rows)));
  const col = (n: string) => columns.find((c) => c.name === n);
  const colLabel = (n: string) => col(n)?.label ?? n;
  const badRow = rowOfError(error);
  const { total, rounded } = itemsTotal(rows);

  const set = (key: number, field: keyof Row, value: string) =>
    setRows((rs) => rs.map((r) => (r.key === key ? { ...r, [field]: value } : r)));
  const move = (i: number, by: -1 | 1) =>
    setRows((rs) => {
      const copy = [...rs];
      [copy[i], copy[i + by]] = [copy[i + by], copy[i]];
      return copy;
    });

  return (
    <fieldset id={`field-${name}`} className="scroll-mt-24 space-y-4" aria-describedby={`f-${name}-note`}>
      <legend className="text-[15px] font-medium">{label}</legend>
      <input type="hidden" name={`f:${name}`} value={JSON.stringify(toSend(rows))} />
      <input type="hidden" name={`was:${name}`} value={was} />
      <input type="hidden" name={`json:${name}`} value="1" />

      <div id={`f-${name}-note`} className="space-y-1 text-sm">
        {error && (
          <p role="alert" className="flex items-start gap-1.5 rounded-xl bg-danger-soft p-3 font-medium text-danger">
            <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
            {error}
          </p>
        )}
        {help && <p className="text-muted-foreground">{help}</p>}
      </div>

      <ol className="space-y-4">
        {rows.map((r, i) => {
          const n = i + 1;
          const amount = itemAmount(r);
          const id = (field: string) => `item-${r.key}-${field}`;
          return (
            <li
              key={r.key}
              aria-label={fill(labels.item, { n })}
              className={cn("space-y-3 rounded-xl border bg-card p-4", badRow === n && "border-danger ring-2 ring-danger/30")}
            >
              <div className="flex items-center gap-1">
                <span className="mr-auto font-semibold">{fill(labels.item, { n })}</span>
                <Button type="button" variant="ghost" size="icon" disabled={i === 0} onClick={() => move(i, -1)} aria-label={`${labels.moveUp}: ${fill(labels.item, { n })}`}>
                  <ArrowUp className="size-4" aria-hidden />
                </Button>
                <Button type="button" variant="ghost" size="icon" disabled={i === rows.length - 1} onClick={() => move(i, 1)} aria-label={`${labels.moveDown}: ${fill(labels.item, { n })}`}>
                  <ArrowDown className="size-4" aria-hidden />
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  className="text-danger hover:text-danger"
                  onClick={() => setRows((rs) => (rs.length > 1 ? rs.filter((x) => x.key !== r.key) : [blank(nextKey(rs))]))}
                  aria-label={`${labels.remove}: ${fill(labels.item, { n })}`}
                >
                  <Trash2 className="size-4" aria-hidden />
                </Button>
              </div>

              <div className="space-y-1.5">
                <label htmlFor={id("description")} className="text-sm font-medium">
                  {colLabel("description")}
                </label>
                <Textarea
                  id={id("description")}
                  rows={3}
                  value={r.description}
                  maxLength={col("description")?.max_length ?? undefined}
                  onChange={(e) => set(r.key, "description", e.target.value)}
                  className="text-[15px] md:text-[15px]"
                />
              </div>

              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                {(["quantity", "unit", "rate"] as const).map((field) => (
                  <div key={field} className="space-y-1.5">
                    <label htmlFor={id(field)} className="text-sm font-medium">
                      {colLabel(field)}
                    </label>
                    <Input
                      id={id(field)}
                      value={r[field]}
                      inputMode={field === "unit" ? "text" : "decimal"}
                      autoComplete="off"
                      maxLength={col(field)?.max_length ?? undefined}
                      onChange={(e) => set(r.key, field, e.target.value)}
                      className="h-11 text-[15px] md:text-[15px]"
                    />
                  </div>
                ))}
                <div className="space-y-1.5">
                  <span className="block text-sm font-medium">{labels.amount}</span>
                  <span className="flex h-11 items-center font-semibold tabular-nums">{amount === null ? "—" : formatPaise(amount)}</span>
                </div>
              </div>

              <details className="group rounded-lg bg-muted/40" open={!!(r.spec_code || r.specification)}>
                <summary className="cursor-pointer px-3 py-2 text-sm font-medium text-primary">{labels.spec}</summary>
                <div className="space-y-3 px-3 pb-3">
                  <div className="space-y-1.5">
                    <label htmlFor={id("spec_code")} className="text-sm font-medium">
                      {colLabel("spec_code")}
                    </label>
                    <Input
                      id={id("spec_code")}
                      value={r.spec_code}
                      placeholder={col("spec_code")?.example ?? undefined}
                      maxLength={col("spec_code")?.max_length ?? undefined}
                      onChange={(e) => set(r.key, "spec_code", e.target.value)}
                      className="h-11 text-[15px] md:text-[15px]"
                    />
                  </div>
                  <div className="space-y-1.5">
                    <label htmlFor={id("specification")} className="text-sm font-medium">
                      {colLabel("specification")}
                    </label>
                    <Textarea
                      id={id("specification")}
                      rows={4}
                      value={r.specification}
                      maxLength={col("specification")?.max_length ?? undefined}
                      onChange={(e) => set(r.key, "specification", e.target.value)}
                      className="text-[15px] md:text-[15px]"
                    />
                  </div>
                </div>
              </details>
            </li>
          );
        })}
      </ol>

      <Button type="button" variant="outline" onClick={() => setRows((rs) => [...rs, blank(nextKey(rs))])}>
        <Plus className="size-4" aria-hidden />
        {labels.add}
      </Button>

      <div aria-live="polite" className="space-y-1 rounded-xl border bg-muted/30 p-4">
        <p className="flex flex-wrap justify-between gap-2">
          <span>{labels.total}</span>
          <span className="font-semibold tabular-nums">{formatPaise(total)}</span>
        </p>
        <p className="flex flex-wrap justify-between gap-2 font-semibold">
          <span>{labels.putToTender}</span>
          <span className="tabular-nums">{formatINR(rounded)}</span>
        </p>
        <p className="text-sm text-muted-foreground">{labels.calcNote}</p>
      </div>
    </fieldset>
  );
}
