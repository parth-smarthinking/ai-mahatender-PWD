"use client";

import { useActionState, useState } from "react";

import type { Locale } from "@/i18n/config";
import { saveDraftFields, type DraftState } from "@/lib/draft-actions";

import { DraftRow, type FieldLabels, type FormField } from "./draft-field";
import { FormError } from "./form-error";
import { DraftIcon } from "./icons";
import { submitWithoutReset } from "./submit";

export interface FieldGroup {
  title: string; // "1 · Tender identity"
  fields: FormField[];
}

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
  groups,
  labels,
  errors,
}: {
  locale: Locale;
  draftId: string;
  revision: number;
  groups: FieldGroup[];
  labels: FieldLabels & { save: string; saved: string };
  errors: Record<NonNullable<DraftState["error"]>, string>;
}) {
  const [state, action, pending] = useActionState(saveDraftFields, {});
  const [changed, setChanged] = useState(false);

  return (
    <form onSubmit={submitWithoutReset(action)} onInput={() => setChanged(true)}>
      <input type="hidden" name="locale" value={locale} />
      <input type="hidden" name="draft_id" value={draftId} />
      <input type="hidden" name="revision" value={revision} />

      <div className="px-[1.375rem] pb-2">
        {groups.map((g) => (
          <fieldset key={g.title} className="min-w-0">
            <legend className="dr-group w-full">{g.title}</legend>
            {g.fields.map((f) => (
              <DraftRow key={f.name} f={f} labels={labels} />
            ))}
          </fieldset>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-3.5 border-t border-[#e4e2dd] bg-muted px-[1.375rem] py-3.5">
        <button type="submit" disabled={pending} className="pk-btn h-11">
          <DraftIcon name="save" /> {labels.save}
        </button>
        {!changed && !pending && (
          <span role="status" className="flex items-center gap-1.5 text-[0.8125rem] font-semibold text-[#1e7b45]">
            <DraftIcon name="ok" /> {labels.saved}
          </span>
        )}
        <FormError state={state} errors={errors} />
      </div>
    </form>
  );
}
