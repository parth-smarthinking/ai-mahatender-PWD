"use client";

import { Info, Loader2, Sparkles } from "lucide-react";
import { useActionState } from "react";

import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import { readDraftText, type DraftState } from "@/lib/draft-actions";

import { FormError } from "./form-error";
import { SpeechText, type SpeechLabels } from "./speech-text";
import { submitWithoutReset } from "./submit";

/* NOT SHOWN for now: Create tender has no text or speech input. Kept to bring it back on the draft page. */
/** Add or correct the officer's text and let the AI read it again (it never overwrites their values). */
export function ReadAgainForm({
  locale,
  draftId,
  text,
  labels,
  mic,
  errors,
}: {
  locale: Locale;
  draftId: string;
  text: string;
  labels: { textLabel: string; textPlaceholder: string; readAgain: string; reading: string; aiOff: string };
  mic: SpeechLabels;
  errors: Record<NonNullable<DraftState["error"]>, string>;
}) {
  const [state, action, pending] = useActionState(readDraftText, {});
  return (
    <form onSubmit={submitWithoutReset(action)} className="space-y-4">
      <input type="hidden" name="locale" value={locale} />
      <input type="hidden" name="draft_id" value={draftId} />
      <SpeechText name="text" label={labels.textLabel} placeholder={labels.textPlaceholder} defaultValue={text} labels={mic} disabled={pending} />
      {state.aiOff && (
        <p role="alert" className="flex items-start gap-2 rounded-xl bg-warning-soft p-3 text-sm text-warning">
          <Info className="mt-0.5 size-4 shrink-0" aria-hidden />
          {labels.aiOff}
        </p>
      )}
      <FormError state={state} errors={errors} />
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={pending}>
          {pending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Sparkles className="size-4" aria-hidden />}
          {labels.readAgain}
        </Button>
        {pending && <span className="text-sm text-muted-foreground">{labels.reading}</span>}
      </div>
    </form>
  );
}
