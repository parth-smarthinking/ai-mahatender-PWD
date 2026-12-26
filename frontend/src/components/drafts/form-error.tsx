import type { ActionState } from "@/lib/evaluation-actions";

import { DraftIcon } from "./icons";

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
    <p role="alert" className="pk-note pk-note-red">
      <DraftIcon name="warning" />
      <span className="min-w-0 break-words">
        {errors[state.error]} {state.detail && <b>{state.detail}</b>}
      </span>
    </p>
  );
}
