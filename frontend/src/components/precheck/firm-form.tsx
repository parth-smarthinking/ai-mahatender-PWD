"use client";

import { AlertCircle, Building2, Loader2 } from "lucide-react";
import { useActionState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { Locale } from "@/i18n/config";
import { registerCompany } from "@/lib/bidder-actions";
import type { ActionState } from "@/lib/evaluation-actions";

/** Register the bidder's firm once. PAN is required; a PAN already registered is refused. */
export function FirmForm({
  locale,
  labels,
  errors,
}: {
  locale: Locale;
  labels: { name: string; pan: string; gstin: string; submit: string };
  errors: Record<NonNullable<ActionState["error"]>, string>;
}) {
  const [state, action, pending] = useActionState(registerCompany, {});
  const typed = state.error ? state.values : undefined;
  return (
    <form action={action} className="max-w-xl space-y-4">
      <input type="hidden" name="locale" value={locale} />
      <div className="space-y-2">
        <Label htmlFor="firm-name">{labels.name}</Label>
        <Input id="firm-name" name="name" required minLength={2} maxLength={300} defaultValue={typed?.name} className="h-11" />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-2">
          <Label htmlFor="firm-pan">{labels.pan}</Label>
          <Input
            id="firm-pan"
            name="pan"
            required
            maxLength={10}
            pattern="[A-Za-z]{5}[0-9]{4}[A-Za-z]"
            title="ABCDE1234F"
            placeholder="ABCDE1234F"
            defaultValue={typed?.pan}
            className="h-11 uppercase font-bold"
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="firm-gstin">{labels.gstin}</Label>
          <Input id="firm-gstin" name="gstin" maxLength={15} defaultValue={typed?.gstin} className="h-11 uppercase font-bold" />
        </div>
      </div>
      {state.error && (
        <p role="alert" className="flex items-start gap-2 rounded-xl bg-danger-soft p-3 text-sm text-danger">
          <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span>
            {errors[state.error]}
            {state.detail && <span className="block font-medium">{state.detail}</span>}
          </span>
        </p>
      )}
      <Button type="submit" size="lg" disabled={pending}>
        {pending ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <Building2 className="size-5" aria-hidden />}
        {labels.submit}
      </Button>
    </form>
  );
}
