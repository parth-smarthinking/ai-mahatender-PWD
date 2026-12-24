"use client";

import { FileText, Info, Loader2, Sparkles } from "lucide-react";
import { useActionState } from "react";

import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import { createDraft, type DraftState } from "@/lib/draft-actions";

import { FormError } from "./form-error";
import { SpeechText, type SpeechLabels } from "./speech-text";
import { submitWithoutReset } from "./submit";

/**
 * The second way to start: the officer types or speaks the details and presses "Read details".
 * The AI fills what it can (10-20 s) and the officer then walks the same steps to check it.
 * NOT SHOWN for now: the Create tender page offers the template and the form in steps only.
 * To bring it back, render it on app/[lang]/officer/drafts/page.tsx below the TemplatePicker.
 */
export function StartDraftForm({
  locale,
  templates,
  labels,
  mic,
  errors,
}: {
  locale: Locale;
  templates: { key: string; title: string }[];
  labels: {
    template: string;
    textLabel: string;
    textPlaceholder: string;
    readButton: string;
    reading: string;
    aiOff: string;
  };
  mic: SpeechLabels;
  errors: Record<NonNullable<DraftState["error"]>, string>;
}) {
  const [state, action, pending] = useActionState(createDraft, {});

  return (
    <form onSubmit={submitWithoutReset(action)} className="space-y-5">
      <input type="hidden" name="locale" value={locale} />
      {templates.length > 1 ? (
        <label className="block space-y-2">
          <span className="text-[15px] font-medium">{labels.template}</span>
          <select suppressHydrationWarning name="template_key" className="h-11 w-full rounded-lg border bg-background px-3 text-[15px]">
            {templates.map((t) => (
              <option key={t.key} value={t.key}>
                {t.title}
              </option>
            ))}
          </select>
        </label>
      ) : (
        <>
          <input type="hidden" name="template_key" value={templates[0]?.key ?? ""} />
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <FileText className="size-4 shrink-0" aria-hidden />
            {labels.template}: <span className="font-medium text-foreground">{templates[0]?.title}</span>
          </p>
        </>
      )}

      <SpeechText
        name="text"
        label={labels.textLabel}
        placeholder={labels.textPlaceholder}
        defaultValue={state.values?.text}
        labels={mic}
        disabled={pending}
      />

      {state.aiOff && (
        <p role="alert" className="flex max-w-2xl items-start gap-2 rounded-xl bg-warning-soft p-3 text-sm text-warning">
          <Info className="mt-0.5 size-4 shrink-0" aria-hidden />
          {labels.aiOff}
        </p>
      )}
      <FormError state={state} errors={errors} />

      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" name="mode" value="ai" size="lg" disabled={pending}>
          {pending ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <Sparkles className="size-5" aria-hidden />}
          {labels.readButton}
        </Button>
      </div>
      {pending && (
        <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="size-4 animate-spin" aria-hidden />
          {labels.reading}
        </p>
      )}
    </form>
  );
}
