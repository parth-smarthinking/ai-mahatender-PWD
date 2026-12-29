"use client";

import { useActionState, useState, type ReactNode } from "react";

import { FormError } from "@/components/drafts/form-error";
import { DraftIcon } from "@/components/drafts/icons";
import { submitWithoutReset } from "@/components/drafts/submit";
import type { Locale } from "@/i18n/config";
import type { ActionState } from "@/lib/evaluation-actions";

import { saveClause } from "../server/actions";
import type { Clause } from "../server/queries";

export interface EditorLabels {
  clauseTitle: string;
  section: string;
  order: string;
  orderWrong: string;
  text: string;
  textHelp: string;
  labels: string;
  labelsHelp: string;
  locked: string;
  lockedHelp: string;
  lockedBlank: string;
  matchAll: string;
  matchAllHelp: string;
  active: string;
  activeHelp: string;
  save: string;
  saving: string;
  saved: string;
  create: string;
}

/** One clause: its text, place, kinds of work and switches. Saved, it is live at once. */
export function ClauseEditor({
  locale,
  division,
  format,
  clause,
  works,
  sections,
  labels,
  errors,
}: {
  locale: Locale;
  division: string;
  format: string;
  clause?: Clause; // none: a new one
  works: { key: string; title: string }[];
  sections: { key: string; title: string }[];
  labels: EditorLabels;
  errors: Record<NonNullable<ActionState["error"]>, string>;
}) {
  const [state, action, pending] = useActionState(saveClause, {});
  const [changed, setChanged] = useState(false);
  const [locked, setLocked] = useState(clause?.locked ?? false);
  const [text, setText] = useState(clause?.text ?? "");
  const wrong = state.fields ?? {};
  const blanked = locked && /\{\w+\}/.test(text); // the backend refuses it too
  // A label this division no longer has stays visible, or it could never be taken off
  const known = [...works, ...(clause?.labels ?? []).filter((l) => !works.some((w) => w.key === l)).map((l) => ({ key: l, title: l }))];
  const submit = submitWithoutReset(action);

  return (
    <form
      onChange={() => setChanged(true)}
      onSubmit={(e) => {
        setChanged(false);
        submit(e);
      }}
      className="flex flex-col gap-4"
    >
      <input type="hidden" name="locale" value={locale} />
      <input type="hidden" name="division" value={division} />
      <input type="hidden" name="format" value={format} />
      <input type="hidden" name="order_message" value={labels.orderWrong} />
      {clause && <input type="hidden" name="id" value={clause.id} />}
      {clause && <input type="hidden" name="was" value={JSON.stringify(clause)} />}

      <Box label={labels.clauseTitle} error={wrong.title}>
        <input suppressHydrationWarning name="title" required maxLength={300} defaultValue={clause?.title} aria-invalid={!!wrong.title || undefined} className="pk-input" />
      </Box>
      <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_7rem]">
        <Box label={labels.section} error={wrong.section}>
          <select suppressHydrationWarning name="section" required defaultValue={clause?.section ?? sections[0]?.key} className="pk-input">
            {sections.map((s) => (
              <option key={s.key} value={s.key}>{s.title}</option>
            ))}
          </select>
        </Box>
        <Box label={labels.order} error={wrong.sort_order}>
          <input suppressHydrationWarning name="sort_order" required inputMode="numeric" autoComplete="off" defaultValue={clause?.sort_order} aria-invalid={!!wrong.sort_order || undefined} className="pk-input font-mono" />
        </Box>
      </div>
      <Box label={labels.text} help={labels.textHelp} error={blanked ? labels.lockedBlank : wrong.text}>
        <textarea suppressHydrationWarning name="text" required rows={12} value={text} onChange={(e) => setText(e.target.value)} aria-invalid={blanked || !!wrong.text || undefined} className="pk-input cl-text" />
      </Box>

      <fieldset className="flex min-w-0 flex-col gap-2">
        <legend className="mb-1 text-[0.8125rem] font-semibold">{labels.labels}</legend>
        <span className="flex flex-wrap gap-2">
          {known.map((w) => (
            <label key={w.key} className="cl-label">
              <input suppressHydrationWarning type="checkbox" name="labels" value={w.key} defaultChecked={clause?.labels.includes(w.key)} className="size-4 accent-primary" />
              {w.title}
            </label>
          ))}
        </span>
        <span className="pk-hint">{labels.labelsHelp}</span>
        {wrong.labels && <Wrong text={wrong.labels} />}
      </fieldset>

      <Switch name="locked" label={labels.locked} help={labels.lockedHelp} checked={locked} onChange={setLocked} />
      <Switch name="match_all" label={labels.matchAll} help={labels.matchAllHelp} start={clause?.match_all ?? false} />
      <Switch name="active" label={labels.active} help={labels.activeHelp} start={clause?.active ?? true} />

      {(state.detail || state.error !== "invalid") && <FormError state={state} errors={errors} />}
      <div className="flex flex-wrap items-center gap-3.5 border-t border-[#e4e2dd] pt-4">
        <button type="submit" disabled={pending || blanked} className="pk-btn">
          <DraftIcon name="save" /> {pending ? labels.saving : clause ? labels.save : labels.create}
        </button>
        {state.ok && !changed && !pending && (
          <span role="status" className="flex items-center gap-1.5 text-[0.8125rem] font-semibold text-[#1e7b45]">
            <DraftIcon name="ok" /> {labels.saved}
          </span>
        )}
      </div>
    </form>
  );
}

function Wrong({ text }: { text: string }) {
  return (
    <span role="alert" className="pk-hint dr-hintBad">
      <DraftIcon name="warning" size={0.875} /> {text}
    </span>
  );
}

function Box({ label, help, error, children }: { label: string; help?: string; error?: string; children: ReactNode }) {
  return (
    <label className="pk-label">
      {label}
      {children}
      {help && <span className="pk-hint font-normal">{help}</span>}
      {error && <Wrong text={error} />}
    </label>
  );
}

function Switch({ name, label, help, start, checked, onChange }: { name: string; label: string; help: string; start?: boolean; checked?: boolean; onChange?: (on: boolean) => void }) {
  return (
    <label className="flex items-start gap-2.5 text-[0.8125rem] font-semibold">
      <input
        suppressHydrationWarning
        type="checkbox"
        name={name}
        {...(onChange ? { checked, onChange: (e) => onChange(e.target.checked) } : { defaultChecked: start })}
        className="mt-px size-[1.125rem] flex-none accent-primary"
      />
      <span>
        {label}
        <span className="pk-hint block font-normal">{help}</span>
      </span>
    </label>
  );
}
