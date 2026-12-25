"use client";

import { AlertCircle, Eye, ListPlus, Loader2 } from "lucide-react";
import { useActionState, useState } from "react";

import { Pill } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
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
export function RequirementPicker({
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
  general: PickRow[]; // only in the general conditions: "tick all" covers them only when no other rows are left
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
  const tickable = rows.length > 0 ? rows : general;
  const all = tickable.length > 0 && tickable.every((row) => ticked.includes(row.key));

  const list = (rows: PickRow[]) => (
      <ul className="divide-y rounded-2xl border bg-card">
        {rows.map((row) => (
          <li key={row.key} className="flex items-start gap-3 p-4">
            {canEdit && (
              <input suppressHydrationWarning type="checkbox" id={`pick-${row.key}`} className="mt-1 size-5 shrink-0 accent-primary"
                checked={ticked.includes(row.key)}
                onChange={(e) => setTicked((old) => (e.target.checked ? [...old, row.key] : old.filter((k) => k !== row.key)))} />
            )}
            <div className="min-w-0 space-y-1.5">
              <label htmlFor={`pick-${row.key}`} className="block cursor-pointer text-base font-medium">{row.title}</label>
              {row.values.length > 0 && <p className="text-[15px]">{row.values.join(" · ")}</p>}
              <blockquote className="border-l-4 pl-3 text-sm break-words text-muted-foreground">“{row.quote}”</blockquote>
              <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
                {row.places.map((place, i) => (
                  <a key={i} href={place.href} target="_blank" rel="noopener" className="text-primary underline">{place.label}</a>
                ))}
                {!row.quoteChecked && <Pill tone="warning" Icon={Eye} label={labels.compare} />}
                {row.unclear && <Pill tone="warning" Icon={AlertCircle} label={labels.unclear} />}
              </p>
              <p className="text-sm text-muted-foreground">{row.how}</p>
            </div>
          </li>
        ))}
      </ul>
  );

  return (
    <form action={action} className="space-y-4">
      {Object.entries(fields).map(([name, value]) => <input key={name} type="hidden" name={name} value={value} />)}
      <input type="hidden" name="job_id" value={jobId} />
      {chosen.map((row) => <input key={row.key} type="hidden" name="key" value={row.key} />)}
      {canEdit && (
        <label className="flex w-fit cursor-pointer items-center gap-3 px-4 font-medium">
          <input suppressHydrationWarning type="checkbox" className="size-5 accent-primary" checked={all}
            onChange={() => {
              const keys = tickable.map((row) => row.key);
              setTicked((old) => (all ? old.filter((key) => !keys.includes(key)) : [...new Set([...old, ...keys])]));
            }} />
          {labels.tickAll}
        </label>
      )}
      {list(rows)}
      {general.length > 0 && (
        <details>
          <summary className="cursor-pointer py-2 font-medium">{fill(labels.general, { n: general.length })}</summary>
          {list(general)}
        </details>
      )}
      {state.error && (
        <p role="alert" className="flex items-start gap-2 rounded-xl bg-danger-soft p-3 text-sm text-danger">
          <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span>{errors[state.error]}{state.detail && <span className="block font-medium">{state.detail}</span>}</span>
        </p>
      )}
      {canEdit && (
        <Button type="submit" size="lg" disabled={pending || chosen.length === 0}>
          {pending ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <ListPlus className="size-5" aria-hidden />}
          {fill(labels.add, { n: chosen.length })}
        </Button>
      )}
    </form>
  );
}
