"use client";

import { AlertCircle, Check, Loader2, PenLine } from "lucide-react";
import { useActionState, useState } from "react";

import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { decideCriterion, type ActionState } from "@/lib/evaluation-actions";
import { cn } from "@/lib/utils";

type ResultStatus = "MET" | "NOT_MET" | "UNCLEAR" | "NOT_APPLICABLE";

const chosenColour: Record<ResultStatus, string> = {
  MET: "border-success bg-success-soft text-success",
  NOT_MET: "border-danger bg-danger-soft text-danger",
  UNCLEAR: "border-warning bg-warning-soft text-warning",
  NOT_APPLICABLE: "border-muted bg-muted text-muted-foreground",
};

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
  requiresReview = false,
  allowNotApplicable = false,
  labels,
  statusLabels,
  errors,
}: {
  fields: Record<string, string>;
  systemStatus: ResultStatus;
  officerStatus: ResultStatus | null;
  officerNote: string | null;
  requiresReview?: boolean;
  allowNotApplicable?: boolean;
  labels: {
    accept: string;
    acceptUnclear: string;
    change: string;
    changeTo: string;
    noteRequired: string;
    noteOptional: string;
    notePlaceholder: string;
    save: string;
    tooShort: string;
    cancel: string;
  };
  statusLabels: Record<ResultStatus, string>;
  errors: Record<NonNullable<ActionState["error"]>, string>;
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
  const statuses: ResultStatus[] = allowNotApplicable
    ? ["MET", "NOT_MET", "UNCLEAR", "NOT_APPLICABLE"] : ["MET", "NOT_MET", "UNCLEAR"];

  const hidden = Object.entries(fields).map(([name, value]) => <input key={name} type="hidden" name={name} value={value} />);
  const error = state.error && (
    <p role="alert" className="flex items-start gap-2 rounded-xl bg-danger-soft p-3 text-sm text-danger">
      <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
      <span>
        {errors[state.error]}
        {state.detail && <span className="block font-medium">{state.detail}</span>}
      </span>
    </p>
  );

  if (!editing) {
    return (
      <div className="space-y-3">
        {systemStatus === "UNCLEAR" && officerStatus === null && <p className="text-sm text-warning">{labels.acceptUnclear}</p>}
        <div className="flex flex-wrap gap-2">
          {(officerStatus !== systemStatus || requiresReview) && (
            <form action={action}>
              {hidden}
              <input type="hidden" name="status" value={systemStatus} />
              <Button type="submit" disabled={pending}>
                {pending ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <Check className="size-5" aria-hidden />}
                {labels.accept}: {statusLabels[systemStatus]}
              </Button>
            </form>
          )}
          <Button type="button" variant="outline" onClick={() => setEditing(true)}>
            <PenLine className="size-5" aria-hidden />
            {labels.change}
          </Button>
        </div>
        {error}
      </div>
    );
  }

  return (
    <form action={action} className="space-y-4 rounded-xl border p-4">
      {hidden}
      {/*
        The choice lives in React state and is sent through this hidden field. (Radio inputs
        would be reset by React after a failed save, to the first checked one, while the
        highlighted button still showed the officer's choice: the wrong answer got saved.)
      */}
      <input type="hidden" name="status" value={choice} />
      <div role="radiogroup" aria-label={labels.changeTo}>
        <p className="mb-2 text-sm font-medium">{labels.changeTo}</p>
        <div className="flex flex-wrap gap-2">
        {statuses.map((s) => (
            <button suppressHydrationWarning
              key={s}
              type="button"
              role="radio"
              aria-checked={choice === s}
              onClick={() => setChoice(s)}
              className={cn(
                "rounded-lg border-2 px-4 py-2 text-[15px] font-medium transition-colors focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none",
                choice === s ? chosenColour[s] : "border-border hover:bg-accent",
              )}
            >
              {statusLabels[s]}
            </button>
          ))}
        </div>
      </div>
      <div className="space-y-2">
        <Label htmlFor={`note-${fields.criterion_id}`}>{overriding ? labels.noteRequired : labels.noteOptional}</Label>
        <Textarea
          id={`note-${fields.criterion_id}`}
          name="note"
          required={overriding}
          minLength={overriding ? 10 : undefined}
          maxLength={4000}
          title={overriding ? labels.tooShort : undefined}
          defaultValue={state.error ? state.values?.note : (officerNote ?? "")}
          placeholder={labels.notePlaceholder}
          className="min-h-24 text-[15px]"
        />
      </div>
      {error}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={pending}>
          {pending ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <Check className="size-5" aria-hidden />}
          {labels.save}
        </Button>
        <Button type="button" variant="ghost" onClick={() => setEditing(false)}>
          {labels.cancel}
        </Button>
      </div>
    </form>
  );
}
