"use client";

import { useActionState } from "react";

import type { Locale } from "@/i18n/config";
import { chooseDraftValue, type DraftState } from "@/lib/draft-actions";

import { FormError } from "./form-error";

/** Two values for one field: keep the officer's, or take the one the AI read. Either answer settles it. */
export function ChooseValue({
  locale,
  draftId,
  revision,
  field,
  yours,
  text,
  labels,
  errors,
}: {
  locale: Locale;
  draftId: string;
  revision: number;
  field: string;
  yours: string;
  text: string;
  labels: { keepMine: string; useText: string };
  errors: Record<NonNullable<DraftState["error"]>, string>;
}) {
  const [state, action, pending] = useActionState(chooseDraftValue, {});
  return (
    <form action={action} className="flex flex-wrap items-center gap-2.5">
      <input type="hidden" name="locale" value={locale} />
      <input type="hidden" name="draft_id" value={draftId} />
      <input type="hidden" name="revision" value={revision} />
      <input type="hidden" name="field" value={field} />
      <button type="submit" name="value" value={yours} disabled={pending} className="pk-btn2 dr-low">
        {labels.keepMine}
      </button>
      <button type="submit" name="value" value={text} disabled={pending} className="pk-btn h-9">
        {labels.useText}
      </button>
      <FormError state={state} errors={errors} />
    </form>
  );
}
