"use client";

import { AlertCircle, CheckCheck, CircleX, Loader2 } from "lucide-react";
import { useActionState, useState } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import { passTogether, type ActionState } from "@/lib/evaluation-actions";
import { fill } from "@/lib/format";

type Labels = Record<
  "passAll" | "passAllTitle" | "passAllReview" | "passAllClear" | "passAllFailed" | "reasonLabel" | "reasonHint" | "tooShort" | "cancel",
  string
>;

/**
 * "Pass all" of one box. The officer first sees which items the system could not confirm and
 * gives one reason for them. Failed items are never passed this way.
 */
export function PassAll({
  area, review, clear, failed, fields, labels, errors,
}: {
  area: string;
  review: { id: string; title: string }[]; // the system could not confirm these
  clear: string[]; // ids it cleared, not accepted yet
  failed: number; // left out
  fields: Record<string, string>;
  labels: Labels;
  errors: Record<NonNullable<ActionState["error"]>, string>;
}) {
  const [open, setOpen] = useState(false);
  const [state, action, pending] = useActionState(async (prev: ActionState, form: FormData) => {
    const result = await passTogether(prev, form);
    if (result.ok) setOpen(false);
    return result;
  }, {});
  const n = review.length + clear.length;
  const label = fill(labels.passAll, { n });
  return (
    <Dialog open={open} onOpenChange={(next) => { if (!pending) setOpen(next); }}>
      <DialogTrigger asChild>
        <Button type="button" size="sm" variant="outline" className="border-success/40 text-success" aria-label={`${area}: ${label}`}>
          <CheckCheck className="size-4" aria-hidden />{label}
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogTitle>{fill(labels.passAllTitle, { area, n })}</DialogTitle>
        <form action={action} className="space-y-4">
          {Object.entries(fields).map(([name, value]) => <input key={name} type="hidden" name={name} value={value} />)}
          {[...review.map((i) => i.id), ...clear].map((id) => <input key={id} type="hidden" name="criterion_id" value={id} />)}
          <DialogDescription>
            {review.length > 0 ? fill(labels.passAllReview, { n: review.length }) : fill(labels.passAllClear, { n: clear.length })}
          </DialogDescription>
          {review.length > 0 && (
            <ul className="max-h-56 list-disc space-y-1 overflow-y-auto rounded-xl border border-warning/30 bg-warning-soft py-3 pr-3 pl-7 text-[15px]">
              {review.map((i) => <li key={i.id}>{i.title}</li>)}
            </ul>
          )}
          {review.length > 0 && clear.length > 0 && <p className="text-[15px] text-success">{fill(labels.passAllClear, { n: clear.length })}</p>}
          {failed > 0 && (
            <p className="flex items-start gap-2 rounded-xl bg-danger-soft p-3 text-[15px] text-danger">
              <CircleX className="mt-0.5 size-5 shrink-0" aria-hidden />{fill(labels.passAllFailed, { n: failed })}
            </p>
          )}
          {review.length > 0 && (
            <label className="block space-y-1 text-sm">
              <span className="font-medium">{labels.reasonLabel}</span>
              <Textarea name="note" required minLength={10} maxLength={4000} title={labels.tooShort} placeholder={labels.reasonHint}
                defaultValue={state.values?.note} className="min-h-16 text-[15px]" />
            </label>
          )}
          {state.error && (
            <p role="alert" className="flex items-start gap-2 rounded-xl bg-danger-soft p-3 text-sm text-danger">
              <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
              <span>{errors[state.error]}{state.detail && <span className="block font-medium">{state.detail}</span>}</span>
            </p>
          )}
          <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
            <Button type="button" variant="outline" disabled={pending} onClick={() => setOpen(false)}>{labels.cancel}</Button>
            <Button type="submit" disabled={pending}>
              {pending ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <CheckCheck className="size-5" aria-hidden />}{label}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
