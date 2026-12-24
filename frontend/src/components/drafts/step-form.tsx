"use client";

import { ArrowLeft, ArrowRight, Loader2 } from "lucide-react";
import { useActionState } from "react";

import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import { saveDraftStep, type DraftState } from "@/lib/draft-actions";

import { DraftField, type FieldLabels, type FormField } from "./draft-field";
import { FormError } from "./form-error";
import { submitWithoutReset } from "./submit";

/**
 * The boxes of one step, with Back and Next. Both buttons save this step first, so nothing
 * typed is lost when the officer goes back; only Next waits for the step to be right.
 * The parent gives this form key={revision}, so after a save it starts from the saved values.
 */
export function StepForm({
  locale,
  draftId,
  revision,
  step,
  last,
  fields,
  labels,
  errors,
}: {
  locale: Locale;
  draftId: string;
  revision: number;
  step: number;
  last: boolean;
  fields: FormField[];
  labels: FieldLabels & { back: string; next: string; toReview: string; saving: string };
  errors: Record<NonNullable<DraftState["error"]>, string>;
}) {
  const [state, action, pending] = useActionState(saveDraftStep, {});

  return (
    <form onSubmit={submitWithoutReset(action)} className="space-y-6">
      <input type="hidden" name="locale" value={locale} />
      <input type="hidden" name="draft_id" value={draftId} />
      <input type="hidden" name="revision" value={revision} />
      <input type="hidden" name="step" value={step} />

      {fields.map((f) => (
        <DraftField key={f.name} f={f} labels={labels} />
      ))}

      <FormError state={state} errors={errors} />

      <div className="flex flex-wrap items-center gap-3 border-t pt-5">
        {step > 1 && (
          <Button type="submit" name="go" value="back" size="lg" variant="outline" disabled={pending}>
            <ArrowLeft className="size-5" aria-hidden />
            {labels.back}
          </Button>
        )}
        <Button type="submit" name="go" value="next" size="lg" disabled={pending} className="ml-auto">
          {pending && <Loader2 className="size-5 animate-spin" aria-hidden />}
          {last ? labels.toReview : labels.next}
          {!pending && <ArrowRight className="size-5" aria-hidden />}
        </Button>
        {pending && (
          <span role="status" className="sr-only">
            {labels.saving}
          </span>
        )}
      </div>
    </form>
  );
}
