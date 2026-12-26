"use client";

import { AlertCircle, CheckCircle2, Loader2 } from "lucide-react";
import { useActionState, type ReactNode } from "react";

import type { ActionState } from "@/lib/evaluation-actions";

import { useConfirmSubmit } from "./confirm-dialog";
import { Button } from "./ui/button";

/**
 * A single button that runs a Server Action (start evaluation, accept all, finalize ...).
 * It asks for confirmation first when `confirm` is given, shows a spinner while working,
 * and shows the backend's message if it refuses (for example the 409 "not decided: C4").
 */
export function ActionButton({
  action,
  fields,
  label,
  icon,
  confirm,
  danger,
  variant = "default",
  size = "lg",
  doneLabel,
  errors,
  className,
  look,
  children,
}: {
  action: (prev: ActionState, formData: FormData) => Promise<ActionState>;
  fields: Record<string, string>;
  label: string;
  icon?: ReactNode; // an element like <Play />: a server page can pass JSX, not a component function
  confirm?: string;
  danger?: boolean; // it removes something: the question is shown in red
  variant?: "default" | "outline" | "secondary" | "ghost" | "destructive";
  size?: "default" | "sm" | "lg";
  doneLabel?: string;
  errors: Record<NonNullable<ActionState["error"]>, string>;
  className?: string;
  /** The button's classes ("rg-btn2 h-9"), for the pages that follow the new design */
  look?: string;
  children?: ReactNode;
}) {
  const [state, formAction, pending] = useActionState(action, {});
  const askFirst = useConfirmSubmit(confirm ? { title: label, message: confirm, action: label, danger } : null);
  return (
    <form
      action={formAction}
      className={className}
      onSubmit={askFirst}
    >
      {Object.entries(fields).map(([name, value]) => (
        <input key={name} type="hidden" name={name} value={value} />
      ))}
      {children}
      {look ? (
        <button suppressHydrationWarning type="submit" disabled={pending} aria-busy={pending} className={look}>
          {label}
        </button>
      ) : (
        <Button type="submit" variant={variant} size={size} disabled={pending}>
          {pending ? <Loader2 className="size-5 animate-spin" aria-hidden /> : icon}
          {label}
        </Button>
      )}
      {state.error && (
        <p role="alert" className={look ? "rg-box rg-red mt-2 max-w-md font-normal whitespace-normal" : "mt-2 flex max-w-md items-start gap-2 rounded-xl bg-danger-soft p-3 text-sm text-danger"}>
          {!look && <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />}
          <span>
            {errors[state.error]}
            {state.detail && <span className="block font-medium">{state.detail}</span>}
          </span>
        </p>
      )}
      {state.ok && doneLabel && (
        <p role="status" className="mt-2 flex items-center gap-2 text-sm text-success">
          <CheckCircle2 className="size-4" aria-hidden />
          {doneLabel}
        </p>
      )}
    </form>
  );
}
