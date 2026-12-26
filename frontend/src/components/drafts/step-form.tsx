"use client";

import { useActionState } from "react";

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
    <form onSubmit={submitWithoutReset(action)}>
      <input type="hidden" name="locale" value={locale} />
      <input type="hidden" name="draft_id" value={draftId} />
      <input type="hidden" name="revision" value={revision} />
      <input type="hidden" name="step" value={step} />

      <div className="dr-fields">
        {fields.map((f) => (
          <DraftField key={f.name} f={f} labels={labels} />
        ))}
      </div>

      <FormError state={state} errors={errors} />

      {/* Enter in a box means "next": the first button of a form is the one it presses */}
      <button type="submit" name="go" value="next" tabIndex={-1} aria-hidden className="sr-only" />
      <div className="dr-foot">
        {step > 1 && (
          <button type="submit" name="go" value="back" disabled={pending} className="pk-btn2">
            ← {labels.back}
          </button>
        )}
        <button type="submit" name="go" value="next" disabled={pending} className="pk-btn">
          {pending ? labels.saving : `${last ? labels.toReview : labels.next} →`}
        </button>
      </div>
    </form>
  );
}
