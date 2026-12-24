import type { BidStatus, CriterionStatus } from "@/dummy-data/types";

/**
 * A bid's overall result from its criterion results (same rule as the backend):
 * any "not met" disqualifies; otherwise any "unclear" needs a clarification.
 */
export function overallStatus(results: { status: CriterionStatus }[]): BidStatus {
  if (results.some((r) => r.status === "not_met")) return "disqualified";
  if (results.some((r) => r.status === "unclear")) return "clarification";
  return "qualified";
}
