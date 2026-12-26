"use client";

import { useActionState, useState } from "react";

import { rich } from "@/components/paper";
import type { Locale } from "@/i18n/config";
import { createDraft, type DraftState } from "@/lib/draft-actions";
import { fill } from "@/lib/format";

import { useChosenTemplate } from "./chosen-template";
import { FormError } from "./form-error";
import { DraftIcon } from "./icons";
import { submitWithoutReset } from "./submit";

export interface TemplateChoice {
  key: string;
  title: string;
  search: string; // the English name can be searched on the Marathi page too
  division: string;
  yours: boolean; // the officer's own division
  steps: number;
  fields: number;
}

/**
 * Start a draft: find the division's template, pick it, open its form at step 1. No AI is
 * needed. The officer's own division is picked in advance; when it is not known nothing is,
 * so that nobody opens the wrong division's form by pressing the button straight away.
 */
export function TemplatePicker({
  locale,
  templates,
  labels,
  noOffice,
  errors,
}: {
  locale: Locale;
  templates: TemplateChoice[];
  labels: {
    choose: string;
    count: string;
    countOne: string;
    yours: string;
    open: string;
    opening: string;
    facts: string;
    search: string;
    noMatch: string;
    chosen: string;
    pickFirst: string;
    stepsWord: string;
    fieldsWord: string;
  };
  noOffice: string;
  errors: Record<NonNullable<DraftState["error"]>, string>;
}) {
  const [state, action, pending] = useActionState(createDraft, {});
  const [chosen, setChosen] = useChosenTemplate();
  const [query, setQuery] = useState("");
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const shown = templates.filter((t) => {
    const text = `${t.title} ${t.search} ${t.division}`.toLowerCase();
    return words.every((w) => text.includes(w));
  });
  const picked = templates.find((t) => t.key === chosen);

  return (
    <form onSubmit={submitWithoutReset(action)} className="flex flex-col gap-3.5 px-[1.375rem] pt-4 pb-[1.375rem]">
      <input type="hidden" name="locale" value={locale} />
      <input type="hidden" name="mode" value="manual" />
      <input type="hidden" name="template_key" value={chosen} />

      <label className="dr-search">
        <span>
          <DraftIcon name="search" size={1.125} />
        </span>
        <input
          suppressHydrationWarning
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={labels.search}
          aria-label={labels.search}
          className="pk-input"
        />
      </label>

      <div className="dr-listHead">
        <span id="template-list">{labels.choose}</span>
        <i aria-hidden />
        <span className="pk-chip pk-navy">{templates.length === 1 ? labels.countOne : fill(labels.count, { n: templates.length })}</span>
      </div>

      <div role="radiogroup" aria-labelledby="template-list" className="dr-templates">
        {shown.length === 0 && <p className="px-4 py-3.5 text-[0.8125rem] text-muted-foreground">{labels.noMatch}</p>}
        {shown.map((t) => {
          const on = chosen === t.key;
          return (
            <label key={t.key} className="dr-template" data-on={on}>
              <input suppressHydrationWarning type="radio" name="pick" value={t.key} checked={on} onChange={() => setChosen(t.key)} className="sr-only" />
              <span className="dr-radio" aria-hidden>
                {on && <DraftIcon name="tick" size={0.75} />}
              </span>
              <span className="dr-name">
                {t.title}
                <small>
                  {t.division}
                  {t.yours && ` · ${labels.yours}`}
                </small>
              </span>
              <span className="sr-only">{fill(labels.facts, { steps: t.steps, fields: t.fields })}</span>
              <Figure n={t.steps} word={labels.stepsWord} />
              <Figure n={t.fields} word={labels.fieldsWord} />
            </label>
          );
        })}
      </div>

      <FormError state={state} errors={errors} />
      {state.noOffice && (
        <p role="alert" className="pk-note pk-note-warn">
          <DraftIcon name="warning" />
          {noOffice}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-3.5 pt-1">
        <button type="submit" disabled={pending || !picked} className="pk-btn h-[2.875rem] px-[1.375rem] text-[0.875rem]">
          {pending ? labels.opening : labels.open} <DraftIcon name="arrowRight" />
        </button>
        <span role="status" className="min-w-0 text-[0.8125rem] text-muted-foreground">
          {picked ? rich(labels.chosen, { title: <b className="text-foreground">{picked.title}</b> }) : labels.pickFirst}
        </span>
      </div>
    </form>
  );
}

function Figure({ n, word }: { n: number; word: string }) {
  return (
    <span className="dr-figure" aria-hidden>
      <b>{String(n).padStart(2, "0")}</b>
      <span>{word}</span>
    </span>
  );
}
