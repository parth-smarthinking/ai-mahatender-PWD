"use client";

import { useActionState, type ReactNode } from "react";

import type { Locale } from "@/i18n/config";
import { generateDraft, type DraftState } from "@/lib/draft-actions";

import { FormError } from "./form-error";
import { DraftIcon } from "./icons";
import { submitWithoutReset } from "./submit";

/**
 * Make the DTP, notice and BOQ. If a value doesn't fit its space, the error links to that field.
 * `back` and `children` are what stands before and after the button.
 */
export function GenerateForm({
  locale,
  draftId,
  label,
  goToField,
  disabled,
  main,
  fieldLinks,
  errors,
  className,
  back,
  children,
}: {
  locale: Locale;
  draftId: string;
  label: string;
  goToField: string;
  disabled?: boolean;
  main?: boolean; // the next thing to do: a filled button
  fieldLinks: Record<string, string>; // where each field is edited
  errors: Record<NonNullable<DraftState["error"]>, string>;
  className?: string;
  back?: ReactNode;
  children?: ReactNode;
}) {
  const [state, action, pending] = useActionState(generateDraft, {});
  return (
    <form onSubmit={submitWithoutReset(action)} className="flex flex-col gap-3.5">
      <input type="hidden" name="locale" value={locale} />
      <input type="hidden" name="draft_id" value={draftId} />
      <div className={className}>
        {back}
        <button type="submit" disabled={disabled || pending} className={main ? "pk-btn h-11" : "pk-btn2 dr-tall"}>
          <DraftIcon name="makePaper" /> {label}
        </button>
        {children}
      </div>
      <FormError state={state} errors={errors} />
      {state.field && fieldLinks[state.field] && (
        <a href={fieldLinks[state.field]} className="w-fit text-[0.8125rem] font-semibold text-primary underline">
          {goToField}
        </a>
      )}
    </form>
  );
}
