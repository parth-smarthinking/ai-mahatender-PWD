"use client";

import { useActionState } from "react";

import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries";
import { createBid } from "@/lib/tender-actions";

const field = "rg-field tracking-normal";

/** The last row of the list: a new bidder. Saving it opens the bidder's first step. */
export function AddBidder({
  locale,
  tenderId,
  labels: b,
  errors,
}: {
  locale: Locale;
  tenderId: string;
  labels: Dictionary["bidders"];
  errors: Dictionary["tenderDetail"]["bidErrors"];
}) {
  const [state, action, pending] = useActionState(createBid, {});
  const typed = state.error ? state.values : undefined;
  return (
    <form action={action} className="flex flex-wrap items-end gap-2.5 border-t bg-card px-4 py-3.5">
      <input type="hidden" name="locale" value={locale} />
      <input type="hidden" name="tender_id" value={tenderId} />
      <h2 className="basis-full text-[0.8125rem] font-bold tracking-normal">{b.add}</h2>
      {state.error && (
        <p role="alert" className="rg-box rg-red basis-full">
          {errors[state.error]}
        </p>
      )}
      <label className={`${field} flex-[2_1_12.5rem]`}>
        <span>
          {b.firm} <span aria-hidden>*</span>
        </span>
        <input suppressHydrationWarning name="company" required minLength={2} maxLength={300} defaultValue={typed?.company} className="rg-input px-2" />
      </label>
      <label className={`${field} flex-[1_1_7.5rem]`}>
        {b.pan}
        <input suppressHydrationWarning name="pan" maxLength={10} pattern="[A-Za-z]{5}[0-9]{4}[A-Za-z]" title="ABCDE1234F" defaultValue={typed?.pan} className="rg-input px-2 uppercase" />
      </label>
      <label className={`${field} flex-[1_1_9.375rem]`}>
        {b.gstin}
        <input suppressHydrationWarning name="gstin" maxLength={15} defaultValue={typed?.gstin} className="rg-input px-2 uppercase" />
      </label>
      <label className={`${field} flex-[1_1_9.375rem]`}>
        {b.bidId}
        <input suppressHydrationWarning name="official_bid_id" maxLength={100} defaultValue={typed?.officialBidId} className="rg-input px-2" />
      </label>
      <button suppressHydrationWarning type="submit" disabled={pending} className="rg-btn h-[2.125rem]">
        {b.addButton}
      </button>
    </form>
  );
}
