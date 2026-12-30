"use client";

import { useActionState, useState } from "react";

import type { Locale } from "@/i18n/config";
import { approveDraftVersion, type DraftState } from "@/lib/draft-actions";

import { FormError } from "./form-error";
import { DraftIcon } from "./icons";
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
  changed,
}: {
  locale: Locale;
  draftId: string;
  version: number;
  labels: { approveCheck: string; approve: string; acceptChanges: string };
  changed?: boolean; // the Word files were edited: that is confirmed as well
  errors: Record<NonNullable<DraftState["error"]>, string>;
}) {
  const [state, action, pending] = useActionState(approveDraftVersion, {});
  const [reviewed, setReviewed] = useState(false);
  const [accepted, setAccepted] = useState(false);
  return (
    <form onSubmit={submitWithoutReset(action)} className="flex flex-col gap-3">
      <input type="hidden" name="locale" value={locale} />
      <input type="hidden" name="draft_id" value={draftId} />
      <input type="hidden" name="version" value={version} />
      <label className="flex items-center gap-2.5 text-[0.84375rem]">
        <input suppressHydrationWarning type="checkbox" checked={reviewed} onChange={(e) => setReviewed(e.target.checked)} className="my-[3px] mr-[3px] ml-1 size-[1.125rem] flex-none accent-primary" />
        {labels.approveCheck}
      </label>
      {changed && (
        <label className="flex items-center gap-2.5 text-[0.84375rem]">
          <input suppressHydrationWarning type="checkbox" name="accept_changes" checked={accepted} onChange={(e) => setAccepted(e.target.checked)} className="my-[3px] mr-[3px] ml-1 size-[1.125rem] flex-none accent-primary" />
          {labels.acceptChanges}
        </label>
      )}
      <button type="submit" disabled={!reviewed || (changed && !accepted) || pending} className="pk-btn dr-approve">
        <DraftIcon name="shield" /> {labels.approve}
      </button>
      <FormError state={state} errors={errors} />
    </form>
  );
}
