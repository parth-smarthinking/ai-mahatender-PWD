"use client";

import { useActionState, useState } from "react";

import { Tag } from "@/components/register";
import { addRequirements, type ActionState } from "@/lib/evaluation-actions";
import { fill } from "@/lib/format";

export interface PickRow {
  key: string;
  title: string;
  values: string[]; // "Required amount (₹): 17000"
  how: string; // how it will be checked
  quote: string;
  quoteChecked: boolean;
  unclear: boolean; // two different values: only the officer can say which is right
  ticked: boolean; // to begin with
  places: { href: string; label: string }[]; // the page it comes from first
}

/** What is left of the AI's suggestions. The clear ones start ticked; the officer decides the rest. */
export function SuggestionPicker({
  fields,
  jobId,
  rows,
  general,
  canEdit,
  labels,
  errors,
}: {
  fields: Record<string, string>;
  jobId: string;
  rows: PickRow[];
  general: PickRow[]; // only in the general conditions: never ticked by "tick all"
  canEdit: boolean;
  labels: { tickAll: string; add: string; compare: string; unclear: string; general: string };
  errors: Record<NonNullable<ActionState["error"]>, string>;
}) {
  const [ticked, setTicked] = useState<string[]>(() => rows.filter((row) => row.ticked).map((row) => row.key));
  const [state, action, pending] = useActionState(async (prev: ActionState, form: FormData) => {
    const result = await addRequirements(prev, form);
    if (result.ok) setTicked([]);
    return result;
  }, {});
  const chosen = [...rows, ...general].filter((row) => ticked.includes(row.key));
  const all = rows.length > 0 && rows.every((row) => ticked.includes(row.key));

  const list = (items: PickRow[]) =>
    items.map((row) => (
      <li key={row.key} className="flex items-start gap-2.5 border-b border-[#e4e2dd] px-4 py-3 text-[0.8125rem] leading-[1.45]">
        {canEdit && (
          <input suppressHydrationWarning type="checkbox" id={`pick-${row.key}`} className="mt-0.5 size-4 shrink-0 accent-primary" checked={ticked.includes(row.key)}
            onChange={(e) => setTicked((old) => (e.target.checked ? [...old, row.key] : old.filter((k) => k !== row.key)))} />
        )}
        <div className="min-w-0">
          <label htmlFor={`pick-${row.key}`} className="font-bold">
            {row.title}
          </label>
          {row.values.length > 0 && <div>{row.values.join(" · ")}</div>}
          <div className="[overflow-wrap:anywhere] text-muted-foreground">“{row.quote}”</div>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            {row.places.map((place, i) => (
              <a key={i} href={place.href} target="_blank" rel="noopener" className="rg-link">
                {place.label}
              </a>
            ))}
            {!row.quoteChecked && <Tag colour="amber" className="normal-case">{labels.compare}</Tag>}
            {row.unclear && <Tag colour="amber" className="normal-case">{labels.unclear}</Tag>}
          </div>
          <div className="text-[0.75rem] text-muted-foreground">{row.how}</div>
        </div>
      </li>
    ));

  return (
    <form action={action}>
      {Object.entries(fields).map(([name, value]) => (
        <input key={name} type="hidden" name={name} value={value} />
      ))}
      <input type="hidden" name="job_id" value={jobId} />
      {chosen.map((row) => (
        <input key={row.key} type="hidden" name="key" value={row.key} />
      ))}
      {canEdit && rows.length > 0 && (
        <label className="flex items-center gap-2.5 border-b border-[#e4e2dd] px-4 py-2.5 text-[0.8125rem] font-semibold">
          <input suppressHydrationWarning type="checkbox" className="size-4 accent-primary" checked={all}
            onChange={() => {
              const keys = rows.map((row) => row.key);
              setTicked((old) => (all ? old.filter((key) => !keys.includes(key)) : [...new Set([...old, ...keys])]));
            }} />
          {labels.tickAll}
        </label>
      )}
      <ul>{list(rows)}</ul>
      {general.length > 0 && (
        <details>
          <summary className="cursor-pointer px-4 py-2.5 text-[0.8125rem] font-semibold">{fill(labels.general, { n: general.length })}</summary>
          <ul>{list(general)}</ul>
        </details>
      )}
      {(canEdit || state.error) && (
        <div className="flex flex-col items-start gap-2 px-4 py-3">
          {state.error && (
            <p role="alert" className="rg-box rg-red">
              {errors[state.error]}
              {state.detail && <span className="block font-semibold">{state.detail}</span>}
            </p>
          )}
          {canEdit && (
            <button suppressHydrationWarning type="submit" disabled={pending || chosen.length === 0} className="rg-btn h-9">
              {fill(labels.add, { n: chosen.length })}
            </button>
          )}
        </div>
      )}
    </form>
  );
}
