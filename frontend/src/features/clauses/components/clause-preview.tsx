"use client";

import { useActionState, useState } from "react";

import { ClauseGroups } from "@/components/drafts/clause-groups";
import { FormError } from "@/components/drafts/form-error";
import { submitWithoutReset } from "@/components/drafts/submit";
import type { Locale } from "@/i18n/config";
import type { ActionState } from "@/lib/evaluation-actions";
import { fill } from "@/lib/format";

import { previewClauses } from "../server/actions";

/** Tick kinds of work and see which clauses a tender with them would print. */
export function ClausePreview({
  locale,
  division,
  format,
  works,
  sections,
  labels,
  errors,
}: {
  locale: Locale;
  division: string;
  format: string;
  works: { key: string; title: string }[];
  sections: Record<string, string>;
  labels: { title: string; hint: string; show: string; showing: string; result: string; none: string; allWorks: string };
  errors: Record<NonNullable<ActionState["error"]>, string>;
}) {
  const [state, action, pending] = useActionState(previewClauses, {});
  const [picked, setPicked] = useState<string[]>([]);
  return (
    <section aria-labelledby="try" className="pk-card flex flex-col gap-3.5 p-[1.125rem]">
      <div>
        <h2 id="try" className="text-[1rem] font-bold tracking-normal">{labels.title}</h2>
        <p className="pk-hint mt-1">{labels.hint}</p>
      </div>
      <form onSubmit={submitWithoutReset(action)} className="flex flex-wrap items-center gap-2">
        <input type="hidden" name="locale" value={locale} />
        <input type="hidden" name="division" value={division} />
        <input type="hidden" name="format" value={format} />
        {picked.map((key) => (
          <input key={key} type="hidden" name="work_types" value={key} />
        ))}
        {works.map((w) => (
          <label key={w.key} className="cl-label">
            <input
              suppressHydrationWarning
              type="checkbox"
              checked={picked.includes(w.key)}
              onChange={() => setPicked((now) => (now.includes(w.key) ? now.filter((k) => k !== w.key) : [...now, w.key]))}
              className="size-4 accent-primary"
            />
            {w.title}
          </label>
        ))}
        <button type="submit" disabled={pending || picked.length === 0} className="pk-btn2 ml-auto">
          {pending ? labels.showing : labels.show}
        </button>
      </form>
      <FormError state={state} errors={errors} />
      {state.clauses && (
        <div role="status" aria-busy={pending} className="flex flex-col gap-3">
          <p className="text-[0.8125rem] font-semibold">{state.clauses.length ? fill(labels.result, { n: state.clauses.length }) : labels.none}</p>
          <ClauseGroups clauses={state.clauses} works={Object.fromEntries(works.map((w) => [w.key, w.title]))} sections={sections} allWorks={labels.allWorks} />
        </div>
      )}
    </section>
  );
}
