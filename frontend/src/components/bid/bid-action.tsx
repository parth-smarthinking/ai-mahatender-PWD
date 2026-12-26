"use client";

import { useActionState, type ReactNode } from "react";

import { useConfirmSubmit } from "@/components/confirm-dialog";
import type { ActionState } from "@/lib/evaluation-actions";

export type ActionErrors = Record<NonNullable<ActionState["error"]>, string>;

/** What the backend answered when it refused. */
export function Refused({ state, errors }: { state: ActionState; errors: ActionErrors }) {
  if (!state.error) return null;
  return (
    <p role="alert" className="bd-refused">
      {errors[state.error]} {state.detail}
    </p>
  );
}

/** One button that runs a Server Action; it asks first when `confirm` is given. */
export function BidAction({
  action,
  fields,
  label,
  confirm,
  danger,
  disabled,
  title,
  className,
  buttonClass,
  errors,
  children,
}: {
  action: (prev: ActionState, formData: FormData) => Promise<ActionState>;
  fields: Record<string, string>;
  label: string;
  confirm?: string;
  danger?: boolean; // it removes something: the question is shown in red
  disabled?: boolean;
  title?: string;
  className?: string;
  buttonClass: string;
  errors: ActionErrors;
  children?: ReactNode; // what the button shows instead of its label
}) {
  const [state, formAction, pending] = useActionState(action, {});
  const askFirst = useConfirmSubmit(confirm ? { title: label, message: confirm, action: label, danger } : null);
  return (
    <form action={formAction} onSubmit={askFirst} className={className}>
      {Object.entries(fields).map(([name, value]) => (
        <input key={name} type="hidden" name={name} value={value} />
      ))}
      <button type="submit" className={buttonClass} disabled={disabled || pending} aria-busy={pending} title={title}>
        {children ?? label}
      </button>
      <Refused state={state} errors={errors} />
    </form>
  );
}
