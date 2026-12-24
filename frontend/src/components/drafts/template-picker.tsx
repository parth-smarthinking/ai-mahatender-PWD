"use client";

import { ArrowRight, Check, Loader2, Search } from "lucide-react";
import { useActionState, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { Locale } from "@/i18n/config";
import { createDraft, type DraftState } from "@/lib/draft-actions";
import { fill } from "@/lib/format";
import { cn } from "@/lib/utils";

import { FormError } from "./form-error";
import { submitWithoutReset } from "./submit";

/**
 * Start a draft: find the division's template, pick it, open its form at step 1. No AI is
 * needed. With several divisions (7 today, more later) a search box over a compact list reads
 * better than big cards: type "nas" and only Nashik is left. A plain <select> would be shorter
 * still, but it can't be searched on most phones and hides the division line.
 * Nothing is picked in advance when there are several, so an officer can't open the wrong
 * division's form by pressing the button straight away.
 */
export function TemplatePicker({
  locale,
  templates,
  labels,
  errors,
}: {
  locale: Locale;
  templates: { key: string; title: string; search: string; division: string; steps: number; fields: number }[];
  labels: {
    choose: string;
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
  errors: Record<NonNullable<DraftState["error"]>, string>;
}) {
  const [state, action, pending] = useActionState(createDraft, {});
  const [chosen, setChosen] = useState(templates.length === 1 ? templates[0].key : "");
  const [query, setQuery] = useState("");
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const shown = templates.filter((t) => {
    const text = `${t.title} ${t.search} ${t.division}`.toLowerCase();
    return words.every((w) => text.includes(w));
  });
  const picked = templates.find((t) => t.key === chosen);

  return (
    <form onSubmit={submitWithoutReset(action)} className="space-y-4">
      <input type="hidden" name="locale" value={locale} />
      <input type="hidden" name="mode" value="manual" />
      <input type="hidden" name="template_key" value={chosen} />

      {templates.length > 4 && (
        <div className="relative">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <Input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={labels.search}
            aria-label={labels.search}
            className="h-11 pl-9 text-[15px] md:text-[15px]"
          />
        </div>
      )}

      <fieldset>
        <legend className="mb-2 text-[15px] font-medium">{labels.choose}</legend>
        {shown.length === 0 ? (
          <p className="rounded-xl border border-dashed p-4 text-center text-sm text-muted-foreground">{labels.noMatch}</p>
        ) : (
          <ul className="max-h-[26rem] divide-y divide-rule overflow-y-auto rounded-xl border bg-card">
            {shown.map((t) => {
              const on = chosen === t.key;
              return (
                <li key={t.key}>
                  <label
                    className={cn(
                      "relative flex cursor-pointer items-center gap-3 px-4 py-2.5 transition-colors duration-150 hover:bg-muted/50",
                      "has-[:focus-visible]:bg-muted has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-ring",
                      on && "bg-primary/[0.04] before:absolute before:inset-y-0 before:left-0 before:w-[3px] before:bg-brand-accent",
                    )}
                  >
                    <input suppressHydrationWarning type="radio" name="pick" value={t.key} checked={on} onChange={() => setChosen(t.key)} className="sr-only" />
                    <span
                      className={cn(
                        "flex size-5 shrink-0 items-center justify-center rounded-full border",
                        on && "border-primary bg-primary text-primary-foreground",
                      )}
                      aria-hidden
                    >
                      {on && <Check className="size-3.5" />}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className={cn("block leading-snug", on ? "font-semibold" : "font-medium")}>{t.title}</span>
                      <span className="block text-sm text-muted-foreground">{t.division}</span>
                    </span>
                    {/* the template's size, as figures */}
                    <span className="hidden shrink-0 items-end gap-3 sm:flex" aria-label={fill(labels.facts, { steps: t.steps, fields: t.fields })}>
                      <Figure n={t.steps} word={labels.stepsWord} />
                      <Figure n={t.fields} word={labels.fieldsWord} />
                    </span>
                  </label>
                </li>
              );
            })}
          </ul>
        )}
      </fieldset>

      <FormError state={state} errors={errors} />
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" size="lg" disabled={pending || !picked}>
          {pending && <Loader2 className="size-5 animate-spin" aria-hidden />}
          {pending ? labels.opening : labels.open}
          {!pending && <ArrowRight className="size-5" aria-hidden />}
        </Button>
        <p role="status" className="min-w-0 text-sm text-muted-foreground">
          {picked ? fill(labels.chosen, { title: picked.title }) : labels.pickFirst}
        </p>
      </div>
    </form>
  );
}

function Figure({ n, word }: { n: number; word: string }) {
  return (
    <span className="flex w-11 flex-col items-end" aria-hidden>
      <span className="figures font-display text-[1.3rem] leading-none font-extrabold tracking-tight">{String(n).padStart(2, "0")}</span>
      <span className="mt-0.5 text-[9.5px] tracking-[0.1em] text-muted-foreground uppercase font-bold">{word}</span>
    </span>
  );
}
