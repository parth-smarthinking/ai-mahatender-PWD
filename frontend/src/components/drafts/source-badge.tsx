import type { FieldSource } from "@/lib/drafts-api";

import { DraftIcon } from "./icons";

/** Where a value came from: AI (hover shows the officer's words it was read from), You, Template, or a money rule. */
export function SourceBadge({ source, label, hint, small }: { source: FieldSource; label: string; hint?: string; small?: boolean }) {
  return (
    <span title={hint} className="dr-source" data-from={source} data-small={small}>
      <DraftIcon name={source === "rule" ? "calculator" : source} size={small ? 0.75 : 0.8125} /> {label}
    </span>
  );
}
