"use client";

import { AlertCircle, Loader2, UserPlus } from "lucide-react";
import { useActionState, useEffect, useRef } from "react";

import type { Locale } from "@/i18n/config";
import { createBid, type CreateBidState } from "@/lib/tender-actions";

import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Label } from "./ui/label";

/** Record a bidder on the tender (POST /tenders/{id}/bids via a Server Action). */
export function AddBidForm({
  locale,
  tenderId,
  labels,
}: {
  locale: Locale;
  tenderId: string;
  labels: {
    companyName: string;
    officialBidId: string;
    compulsory: string;
    pan: string;
    gstin: string;
    addBidButton: string;
    bidErrors: Record<NonNullable<CreateBidState["error"]>, string>;
  };
}) {
  const [state, action, pending] = useActionState(createBid, {});
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => {
    if (state.ok) form.current?.reset();
  }, [state]);

  return (
    <form ref={form} action={action} className="space-y-4">
      <input type="hidden" name="locale" value={locale} />
      <input type="hidden" name="tender_id" value={tenderId} />
      {state.error && (
        <p role="alert" className="flex items-start gap-2 rounded-xl bg-danger-soft p-3 text-sm text-danger">
          <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
          {labels.bidErrors[state.error]}
        </p>
      )}
      <div className="space-y-2">
        <Label htmlFor="official-bid-id">{labels.officialBidId}</Label>
        <Input id="official-bid-id" name="official_bid_id" maxLength={100} defaultValue={state.values?.officialBidId} className="h-11 font-mono" />
      </div>
      <div className="space-y-2">
        <Label htmlFor="company" className="gap-1">
          {labels.companyName}
          <span className="text-base leading-none text-danger" title={labels.compulsory} aria-hidden>*</span>
        </Label>
        <Input id="company" name="company" required minLength={2} maxLength={300} defaultValue={state.values?.company} className="h-11" />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-2">
          <Label htmlFor="pan">{labels.pan}</Label>
          <Input
            id="pan"
            name="pan"
            maxLength={10}
            placeholder="ABCDE1234F"
            defaultValue={state.values?.pan}
            pattern="[A-Za-z]{5}[0-9]{4}[A-Za-z]"
            title="ABCDE1234F"
            className="h-11 uppercase font-bold"
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="gstin">{labels.gstin}</Label>
          <Input id="gstin" name="gstin" maxLength={15} defaultValue={state.values?.gstin} className="h-11 uppercase font-bold" />
        </div>
      </div>
      <Button type="submit" disabled={pending}>
        {pending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <UserPlus className="size-4" aria-hidden />}
        {labels.addBidButton}
      </Button>
    </form>
  );
}
