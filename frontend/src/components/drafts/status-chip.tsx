import type { Draft } from "@/lib/drafts-api";
import { cn } from "@/lib/utils";

import { DraftIcon } from "./icons";

const colours: Record<Draft["status"], string> = { editing: "pk-navy", generated: "pk-amber", approved: "pk-green" };

/** Editing, documents made, or approved (with a tick). */
export function StatusChip({ status, labels }: { status: Draft["status"]; labels: Record<Draft["status"], string> }) {
  return (
    <span className={cn("pk-chip", colours[status])}>
      {status === "approved" && <DraftIcon name="tick" size={0.75} />}
      {labels[status]}
    </span>
  );
}
