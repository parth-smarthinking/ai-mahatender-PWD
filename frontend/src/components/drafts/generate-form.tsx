"use client";

import { Loader2, FileOutput } from "lucide-react";
import { useActionState } from "react";

import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import { generateDraft, type DraftState } from "@/lib/draft-actions";

import { FormError } from "./form-error";
import { submitWithoutReset } from "./submit";

/** Make the DTP, notice and BOQ. If a value doesn't fit its space, the error links to that field. */
export function GenerateForm({
  locale,
  draftId,
  label,
  goToField,
  disabled,
  variant = "default",
  fieldLinks,
  errors,
}: {
  locale: Locale;
  draftId: string;
  label: string;
  goToField: string;
  disabled?: boolean;
  variant?: "default" | "outline";
  fieldLinks?: Record<string, string>; // where each field is edited, when not on this page
  errors: Record<NonNullable<DraftState["error"]>, string>;
}) {
  const [state, action, pending] = useActionState(generateDraft, {});
  return (
    <form onSubmit={submitWithoutReset(action)} className="space-y-3">
      <input type="hidden" name="locale" value={locale} />
      <input type="hidden" name="draft_id" value={draftId} />
      <Button type="submit" size="lg" variant={variant} disabled={disabled || pending}>
        {pending ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <FileOutput className="size-5" aria-hidden />}
        {label}
      </Button>
      <FormError state={state} errors={errors} />
      {state.field && (
        <a href={fieldLinks?.[state.field] ?? `#field-${state.field}`} className="text-sm font-medium text-primary underline underline-offset-4">
          {goToField}
        </a>
      )}
    </form>
  );
}
