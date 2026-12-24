"use client";

import { AlertCircle, FileSearch, Loader2 } from "lucide-react";
import { useActionState } from "react";

import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import { startPrecheck } from "@/lib/bidder-actions";
import type { ActionState } from "@/lib/evaluation-actions";

/** Choose a published tender and start a new check (then the page opens it). */
export function StartCheckForm({
  locale,
  tenders,
  selected,
  labels,
  errors,
}: {
  locale: Locale;
  tenders: { id: string; label: string }[];
  selected?: string;
  labels: { tender: string; start: string };
  errors: Record<NonNullable<ActionState["error"]>, string>;
}) {
  const [state, action, pending] = useActionState(startPrecheck, {});
  return (
    <form action={action} className="space-y-3">
      <input type="hidden" name="locale" value={locale} />
      <label className="block space-y-1.5">
        <span className="block text-sm font-medium">{labels.tender}</span>
        <select suppressHydrationWarning name="tender_id" required defaultValue={selected} className="h-11 w-full rounded-lg border bg-background px-3 text-[15px]">
          {tenders.map((t) => (
            <option key={t.id} value={t.id}>
              {t.label}
            </option>
          ))}
        </select>
      </label>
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
        {pending ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <FileSearch className="size-5" aria-hidden />}
        {labels.start}
      </Button>
    </form>
  );
}
