import { ClipboardCheck, FileText, ListChecks, Users } from "lucide-react";
import Link from "next/link";

import { cn } from "@/lib/utils";

export type TenderTab = "bidders" | "overview" | "criteria" | "evaluation";

/**
 * The parts of a tender, as tabs: bidders and tender documents, or (for tenders evaluated
 * all bids at once, `showEvaluation`) documents, criteria and evaluation. Each tab is its own page (its own URL), so a link
 * can point straight at "Evaluation" and the browser's back button works as people expect.
 * The page tells us which tab is active, so this stays a server component.
 */
export function TenderTabs({
  base,
  active,
  labels,
  showEvaluation,
}: {
  base: string;
  active: TenderTab;
  labels: Record<TenderTab | "documents", string>;
  showEvaluation: boolean;
}) {
  const tabs = showEvaluation
    ? [
        { id: "overview" as const, href: base, Icon: FileText, label: labels.overview },
        { id: "criteria" as const, href: `${base}/criteria`, Icon: ListChecks, label: labels.criteria },
        { id: "evaluation" as const, href: `${base}/evaluation`, Icon: ClipboardCheck, label: labels.evaluation },
      ]
    : [
        { id: "bidders" as const, href: base, Icon: Users, label: labels.bidders },
        { id: "overview" as const, href: `${base}?view=documents`, Icon: FileText, label: labels.documents },
      ];
  return (
    <nav aria-label="Tender" className="mb-5 flex w-fit max-w-full gap-1 overflow-x-auto rounded-full bg-foreground/5 p-1 shadow-[inset_0_1px_2px_rgb(15_23_42/8%)] print:hidden">
      {tabs.map(({ id, href, Icon, label }) => (
        <Link
          key={id}
          href={href}
          aria-current={active === id ? "page" : undefined}
          className={cn(
            "inline-flex shrink-0 items-center gap-2 rounded-full px-3 py-2 text-sm font-semibold sm:px-4 sm:text-[15px] transition-colors",
            active === id
              ? "bg-card text-primary shadow-[0_2px_8px_-3px_rgb(15_23_42/25%)]"
              : "text-muted-foreground hover:text-foreground",
          )}
        >
          <Icon className="hidden size-[18px] sm:block" aria-hidden />
          {label}
        </Link>
      ))}
    </nav>
  );
}
