"use client";

import { useActionState, useState } from "react";

import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import type { Dictionary } from "@/i18n/dictionaries";
import { passAll } from "@/lib/bid-actions";
import type { ActionState } from "@/lib/evaluation-actions";
import { fill } from "@/lib/format";

import { Refused, type ActionErrors } from "./bid-action";

/** "Pass all (3)" of one of the four checks. The ones the system did not pass need a reason. */
export function PassAll({
  fields,
  clear,
  doubtful,
  texts: t,
  board: b,
  errors,
}: {
  fields: Record<string, string>;
  clear: string[]; // criterion ids the system passed
  doubtful: { id: string; title: string }[];
  texts: Dictionary["bidPage"]["results"];
  board: Dictionary["flow"]["board"];
  errors: ActionErrors;
}) {
  const [open, setOpen] = useState(false);
  const [state, action, pending] = useActionState(async (prev: ActionState, form: FormData) => {
    const next = await passAll(prev, form);
    if (next.ok) setOpen(false);
    return next;
  }, {});
  const label = fill(t.passAll, { n: clear.length + doubtful.length });
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <button type="button" className="bd-passAll">{label}</button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{label}</DialogTitle>
          <DialogDescription>{t.passAllText}</DialogDescription>
        </DialogHeader>
        <form action={action} className="bd flex flex-col gap-3 text-[0.8125rem]">
          {Object.entries(fields).map(([name, value]) => <input key={name} type="hidden" name={name} value={value} />)}
          {clear.map((id) => <input key={id} type="hidden" name="clear" value={id} />)}
          <ul className="list-disc space-y-1 pl-5">
            {doubtful.map((one) => <li key={one.id}><input type="hidden" name="item" value={one.id} />{one.title}</li>)}
          </ul>
          <label className="rg-field" data-plain="true">
            {b.reasonLabel}
            <textarea name="note" required minLength={10} maxLength={4000} placeholder={b.reasonHint} defaultValue={state.values?.note} rows={3} className="rg-input" />
          </label>
          <Refused state={state} errors={errors} />
          <div className="flex gap-2">
            <button type="submit" disabled={pending} aria-busy={pending} className="rg-btn">{label}</button>
            <button type="button" disabled={pending} className="rg-btn2" onClick={() => setOpen(false)}>{b.cancel}</button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
