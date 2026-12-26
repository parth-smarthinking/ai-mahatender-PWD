import { Tag, type TagColour } from "@/components/register";
import type { Dictionary } from "@/i18n/dictionaries";
import type { TenderState } from "@/lib/dashboard-api";

const colours: Record<TenderState, TagColour> = {
  draft: "grey",
  published: "teal",
  bid_closed: "grey",
  under_evaluation: "amber",
  evaluated: "green",
  awarded: "green",
  cancelled: "red",
};

/** Where a tender stands. `short` is for the narrow column of the register. */
export function StateTag({ state, dict, short, className }: { state: TenderState; dict: Dictionary; short?: boolean; className?: string }) {
  const r = dict.register;
  return (
    <Tag colour={colours[state]} className={className}>
      {short && state === "under_evaluation" ? r.shortUnderEvaluation : r.states[state]}
    </Tag>
  );
}
