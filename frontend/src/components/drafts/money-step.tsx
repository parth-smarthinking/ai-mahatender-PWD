"use client";

import Link from "next/link";
import { useState, type KeyboardEvent } from "react";

import type { CalculatedName } from "@/lib/drafts-api";

import { DraftIcon } from "./icons";
import { moneyText } from "./setup-names";

export interface MoneyRow {
  name: CalculatedName;
  label: string;
  value: string; // "" until the backend can work it out
  rule: string;
  overridden: boolean;
  error: string | null;
  warnings: string[];
}

export interface MoneyLabels {
  name: string;
  value: string;
  rule: string;
  status: string;
  calculated: string;
  changed: string;
  change: string;
  save: string;
  cancel: string;
  useCalculated: string;
  costFirst: string;
  goToCost: string;
  hint: string;
}

/**
 * The values the backend works out by the division's money rules. The officer confirms them by
 * going on, or changes one; "Use calculated" gives it back to the rule. Part of the step's
 * form: Save and "Use calculated" save this step and stay on it.
 */
export function MoneyStep({ rows, costHref, labels }: { rows: MoneyRow[]; costHref: string | null; labels: MoneyLabels }) {
  if (costHref) {
    return (
      <p className="pk-note pk-note-warn my-4">
        <DraftIcon name="warning" />
        <span>
          {labels.costFirst}{" "}
          <Link href={costHref} className="font-bold underline">
            {labels.goToCost}
          </Link>
        </span>
      </p>
    );
  }
  return (
    <>
      <div className="mt-4 overflow-x-auto rounded-[0.75rem] border border-border" tabIndex={0} role="region" aria-label={labels.value}>
        <table className="pk-table min-w-[35rem]">
          <thead>
            <tr>
              <th scope="col" className="w-[21%]">{labels.name}</th>
              <th scope="col" className="w-[31%]">{labels.value}</th>
              <th scope="col">{labels.rule}</th>
              <th scope="col" className="w-[25%]">{labels.status}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <Row key={row.name} row={row} labels={labels} />
            ))}
          </tbody>
        </table>
      </div>
      <p className="pk-hint my-3">{labels.hint}</p>
    </>
  );
}

function Row({ row, labels }: { row: MoneyRow; labels: MoneyLabels }) {
  const [editing, setEditing] = useState(false);
  // Enter saves this value; without this it would press the form's own "next"
  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key !== "Enter") return;
    e.preventDefault();
    e.currentTarget.parentElement?.querySelector<HTMLButtonElement>('button[value="stay"]')?.click();
  };
  return (
    <tr id={`field-${row.name}`}>
      <th scope="row" className="dr-moneyName">{row.label}</th>
      <td>
        <input type="hidden" name={`was:${row.name}`} value={row.value} />
        {editing ? (
          <div key="edit" className="flex flex-wrap items-center gap-2">
            <input
              suppressHydrationWarning
              autoFocus
              name={`f:${row.name}`}
              defaultValue={row.value}
              onKeyDown={onKeyDown}
              autoComplete="off"
              maxLength={80}
              aria-label={row.label}
              className="pk-input h-9 max-w-[11rem] font-mono"
            />
            <button type="submit" name="go" value="stay" className="pk-btn h-9 px-3.5">{labels.save}</button>
            <button type="button" onClick={() => setEditing(false)} className="pk-btn2 dr-low px-3">{labels.cancel}</button>
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            {/* Sent unchanged, so that "next" also looks at this value's error */}
            <input type="hidden" name={`f:${row.name}`} value={row.value} />
            <b className="font-mono text-[0.9375rem]">{moneyText(row.name, row.value) || "–"}</b>
            <button type="button" onClick={() => setEditing(true)} aria-label={`${labels.change}: ${row.label}`} className="pk-btn2 dr-low px-3 text-[0.75rem]">
              {labels.change}
            </button>
          </div>
        )}
        {row.error && (
          <span className="pk-hint dr-hintBad mt-1.5">
            <DraftIcon name="warning" size={0.875} /> {row.error}
          </span>
        )}
        {row.warnings.map((w) => (
          <span key={w} className="pk-hint dr-hintWarn mt-1.5">
            <DraftIcon name="warning" size={0.875} /> {w}
          </span>
        ))}
      </td>
      <td className="text-muted-foreground">{row.rule || "–"}</td>
      <td>
        <span className={row.overridden ? "pk-chip pk-amber" : "pk-chip pk-green"}>{row.overridden ? labels.changed : labels.calculated}</span>
        {row.overridden && (
          <button type="submit" name="reset" value={row.name} aria-label={`${labels.useCalculated}: ${row.label}`} className="mt-1.5 block cursor-pointer text-[0.75rem] font-semibold text-primary underline">
            {labels.useCalculated}
          </button>
        )}
      </td>
    </tr>
  );
}
