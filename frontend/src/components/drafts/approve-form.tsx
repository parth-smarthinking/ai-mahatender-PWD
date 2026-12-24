"use client";

import { BadgeCheck, Loader2 } from "lucide-react";
import { useActionState, useState } from "react";

import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import { approveDraftVersion, type DraftState } from "@/lib/draft-actions";

import { FormError } from "./form-error";
import { submitWithoutReset } from "./submit";

/**
 * Approval is deliberate: the officer ticks "I have reviewed the DTP, notice and BOQ" before
 * the button works (a tick box instead of a pop-up: it can't be clicked through by habit,
 * and it reads the same on a phone and with a screen reader).
 */
export function ApproveForm({
  locale,
  draftId,
  version,
  labels,
  errors,
}: {
  locale: Locale;
  draftId: string;
  version: number;
  labels: { approveCheck: string; approve: string };
  errors: Record<NonNullable<DraftState["error"]>, string>;
}) {
  const [state, action, pending] = useActionState(approveDraftVersion, {});
  const [reviewed, setReviewed] = useState(false);
  return (
    <form onSubmit={submitWithoutReset(action)} className="space-y-3">
      <input type="hidden" name="locale" value={locale} />
      <input type="hidden" name="draft_id" value={draftId} />
      <input type="hidden" name="version" value={version} />
      <label className="flex items-start gap-3 text-[15px]">
        <input suppressHydrationWarning type="checkbox" checked={reviewed} onChange={(e) => setReviewed(e.target.checked)} className="mt-1 size-5 accent-primary" />
        {labels.approveCheck}
      </label>
      <Button type="submit" size="lg" disabled={!reviewed || pending}>
        {pending ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <BadgeCheck className="size-5" aria-hidden />}
        {labels.approve}
      </Button>
      <FormError state={state} errors={errors} />
    </form>
  );
}
