"use client";

import { CheckCircle2, Loader2, Save } from "lucide-react";
import { useActionState } from "react";

import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import { saveDraftFields, type DraftState } from "@/lib/draft-actions";

import { DraftField, type FieldLabels, type FormField } from "./draft-field";
import { FormError } from "./form-error";
import { submitWithoutReset } from "./submit";

export type { FormField };

/**
 * The template's form, in the template's order. Each value shows where it came from (AI with
 * the officer's own words, You, or Template), plus the backend's error or warning for it.
 * Only changed fields are sent. The parent gives this form key={revision}: after a save the
 * page reloads the draft and the form starts again from the saved values and sources.
 */
export function DraftFieldsForm({
  locale,
  draftId,
  revision,
  fields,
  labels,
  errors,
}: {
  locale: Locale;
  draftId: string;
  revision: number;
  fields: FormField[];
  labels: FieldLabels & { save: string; saved: string };
  errors: Record<NonNullable<DraftState["error"]>, string>;
}) {
  const [state, action, pending] = useActionState(saveDraftFields, {});

  return (
    <form onSubmit={submitWithoutReset(action)} className="space-y-5">
      <input type="hidden" name="locale" value={locale} />
      <input type="hidden" name="draft_id" value={draftId} />
      <input type="hidden" name="revision" value={revision} />

      {fields.map((f) => (
        <DraftField key={f.name} f={f} labels={labels} />
      ))}

      <div className="sticky bottom-0 -mx-6 flex flex-wrap items-center gap-3 border-t bg-card/95 px-6 py-4 backdrop-blur">
        <Button type="submit" size="lg" disabled={pending}>
          {pending ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <Save className="size-5" aria-hidden />}
          {labels.save}
        </Button>
        {state.ok && !pending && (
          <span role="status" className="flex items-center gap-1.5 text-sm text-success">
            <CheckCircle2 className="size-4" aria-hidden />
            {labels.saved}
          </span>
        )}
        <FormError state={state} errors={errors} />
      </div>
    </form>
  );
}
