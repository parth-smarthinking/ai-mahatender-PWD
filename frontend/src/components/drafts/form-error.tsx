import { AlertCircle } from "lucide-react";

import type { ActionState } from "@/lib/evaluation-actions";

/** The red message under a form when the backend refused (its own words in bold). */
export function FormError({
  state,
  errors,
}: {
  state: ActionState;
  errors: Record<NonNullable<ActionState["error"]>, string>;
}) {
  if (!state.error) return null;
  return (
    <p role="alert" className="flex max-w-2xl items-start gap-2 rounded-xl bg-danger-soft p-3 text-sm text-danger">
      <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
      <span>
        {errors[state.error]}
        {state.detail && <span className="block font-medium">{state.detail}</span>}
      </span>
    </p>
  );
}
