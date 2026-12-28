"use client";

import { startTransition, useActionState, useState } from "react";

import { Refused, type ActionErrors } from "@/components/bid/bid-action";
import { addRequirements } from "@/lib/evaluation-actions";

export interface FoundRow {
  key: string;
  title: string;
  unclear: boolean;
  place: { href: string; label: string };
  quote: string;
}

/** What the AI found in the tender papers and is not on the checklist: a tick puts it there. */
export function MoreRequirements({
  fields,
  jobId,
  rows,
  general,
  generalTitle,
  unclear,
  selectAll,
  canEdit,
  errors,
}: {
  fields: Record<string, string>;
  jobId: string;
  rows: FoundRow[];
  general: FoundRow[]; // only in the general conditions
  generalTitle: string;
  unclear: string;
  selectAll: string;
  canEdit: boolean;
  errors: ActionErrors;
}) {
  const [state, action, pending] = useActionState(addRequirements, {});
  const [ticked, setTicked] = useState<string[]>([]);

  function tick(keys: string[]) {
    setTicked(keys);
    const form = new FormData();
    for (const [name, value] of Object.entries(fields)) form.set(name, value);
    form.set("job_id", jobId);
    for (const key of keys) form.append("key", key);
    startTransition(() => action(form));
  }

  const list = (some: FoundRow[]) =>
    some.map((row) => (
      <label key={row.key} className="bd-found">
        <input suppressHydrationWarning type="checkbox" disabled={!canEdit || pending} checked={pending && ticked.includes(row.key)} onChange={() => tick([row.key])} />
        <span>
          <b>{row.title}</b>
          {row.unclear && <> <i className="bd-unclear">{unclear}</i></>}
          <br />
          <span className="bd-muted">
            <a href={row.place.href} target="_blank" rel="noopener" className="hover:underline">{row.place.label}</a> — “{row.quote}”
          </span>
        </span>
      </label>
    ));

  return (
    <div aria-busy={pending}>
      {rows.length > 0 && (
        <label className="bd-found">
          <input suppressHydrationWarning type="checkbox" disabled={!canEdit || pending} checked={pending && rows.every((row) => ticked.includes(row.key))}
            onChange={() => tick(rows.map((row) => row.key))} />
          <b>{selectAll}</b>
        </label>
      )}
      {list(rows)}
      {general.length > 0 && (
        <details>
          <summary className="bd-found">{generalTitle}</summary>
          {list(general)}
        </details>
      )}
      {state.error && <div className="px-4 pb-3"><Refused state={state} errors={errors} /></div>}
    </div>
  );
}
