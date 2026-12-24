import { Building2, ScanText, UserPen, type LucideIcon } from "lucide-react";

import type { FieldSource } from "@/lib/drafts-api";
import { cn } from "@/lib/utils";

const style: Record<FieldSource, [string, LucideIcon]> = {
  ai: ["border-info/40 text-info", ScanText],
  officer: ["border-success/40 text-success", UserPen],
  template: ["border-muted-foreground/35 text-muted-foreground", Building2],
};

/** Where a value came from: AI (hover shows the officer's words it was read from), You, or Template. */
export function SourceBadge({ source, label, hint }: { source: FieldSource; label: string; hint: string }) {
  const [classes, Icon] = style[source];
  return (
    <span title={hint} className={cn("inline-flex shrink-0 items-center gap-1 rounded-full border px-2 py-px text-[11px] font-semibold tracking-wide", classes)}>
      <Icon className="size-3.5" aria-hidden />
      {label}
      <span className="sr-only">: {hint}</span>
    </span>
  );
}
