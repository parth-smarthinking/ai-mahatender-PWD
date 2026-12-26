"use client";

import { useActionState, useState } from "react";

import { Refused, type ActionErrors } from "@/components/bid/bid-action";
import { decideCriterion, type ActionState } from "@/lib/evaluation-actions";
import { cn } from "@/lib/utils";

type ResultStatus = "MET" | "NOT_MET" | "UNCLEAR" | "NOT_APPLICABLE";
const STATUSES: ResultStatus[] = ["MET", "NOT_MET", "UNCLEAR"];

/**
 * The officer's answer for one criterion of one bid.
 * - "Accept" agrees with the system (no note needed).
 * - "Change answer" picks another status; then a reason of 10+ characters is required,
 *   because the audit log must say why a person overruled the rule. The browser checks the
 *   length first (quick feedback) and the backend checks it again (the real rule, 422).
 */
export function DecisionForm({
  fields,
  systemStatus,
  officerStatus,
  officerNote,
  labels,
  statusLabels,
  errors,
}: {
  fields: Record<string, string>;
  systemStatus: ResultStatus;
  officerStatus: ResultStatus | null;
  officerNote: string | null;
  labels: Record<"accept" | "acceptUnclear" | "change" | "changeTo" | "noteRequired" | "noteOptional" | "notePlaceholder" | "save" | "tooShort" | "cancel", string>;
  statusLabels: Record<ResultStatus, string>;
  errors: ActionErrors;
}) {
  const [editing, setEditing] = useState(false);
  const [choice, setChoice] = useState<ResultStatus>(officerStatus ?? systemStatus);
  // Close the editor once the backend has saved the decision (setting state inside the
  // action is fine: it runs in a transition, not during render or in an effect).
  const [state, action, pending] = useActionState(async (prev: ActionState, formData: FormData) => {
    const result = await decideCriterion(prev, formData);
    if (result.ok) setEditing(false);
    return result;
  }, {});
  const overriding = choice !== systemStatus;
  const hidden = Object.entries(fields).map(([name, value]) => <input key={name} type="hidden" name={name} value={value} />);

  if (!editing) {
    return (
      <div className="flex flex-col gap-2">
        {systemStatus === "UNCLEAR" && officerStatus === null && <p className="text-[0.75rem] text-[#7a4d00]">{labels.acceptUnclear}</p>}
        <div className="flex flex-wrap gap-2">
          {officerStatus !== systemStatus && (
            <form action={action}>
              {hidden}
              <input type="hidden" name="status" value={systemStatus} />
              <button type="submit" disabled={pending} aria-busy={pending} className="rg-btn bd-decide">{labels.accept}: {statusLabels[systemStatus]}</button>
            </form>
          )}
          <button type="button" className="rg-btn2 bd-decide" onClick={() => setEditing(true)}>{labels.change}</button>
        </div>
        <Refused state={state} errors={errors} />
      </div>
    );
  }

  return (
    <form action={action} className="flex flex-col gap-3">
      {hidden}
      {/*
        The choice lives in React state and is sent through this hidden field. (Radio inputs
        would be reset by React after a failed save, to the first checked one, while the
        highlighted button still showed the officer's choice: the wrong answer got saved.)
      */}
      <input type="hidden" name="status" value={choice} />
      <div role="radiogroup" aria-label={labels.changeTo} className="flex flex-wrap items-center gap-2">
        <span className="bd-over">{labels.changeTo}</span>
        {STATUSES.map((s) => (
          <button suppressHydrationWarning key={s} type="button" role="radio" aria-checked={choice === s} onClick={() => setChoice(s)}
            className={cn(choice === s ? "rg-btn3" : "rg-btn2", "bd-decide")}>
            {statusLabels[s]}
          </button>
        ))}
      </div>
      <label className="rg-field" data-plain="true">
        {overriding ? labels.noteRequired : labels.noteOptional}
        <textarea name="note" rows={3} required={overriding} minLength={overriding ? 10 : undefined} maxLength={4000} title={overriding ? labels.tooShort : undefined}
          defaultValue={state.error ? state.values?.note : (officerNote ?? "")} placeholder={labels.notePlaceholder} className="rg-input" />
      </label>
      <Refused state={state} errors={errors} />
      <div className="flex gap-2">
        <button type="submit" disabled={pending} aria-busy={pending} className="rg-btn bd-decide">{labels.save}</button>
        <button type="button" className="rg-btn2 bd-decide" onClick={() => setEditing(false)}>{labels.cancel}</button>
      </div>
    </form>
  );
}
