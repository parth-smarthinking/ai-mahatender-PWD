import { FilePenLine, History, ListChecks } from "lucide-react";
import Link from "next/link";

import { cn } from "@/lib/utils";

/** "Fill in steps", "Form and documents" and "History" for one draft; each is its own page (own URL), like the tender tabs. */
export function DraftTabs({ base, active, labels }: { base: string; active: "form" | "draft" | "history"; labels: { form: string; draft: string; history: string } }) {
  const tabs = [
    { id: "form" as const, href: `${base}/form`, Icon: ListChecks },
    { id: "draft" as const, href: base, Icon: FilePenLine },
    { id: "history" as const, href: `${base}/history`, Icon: History },
  ];
  return (
    <nav aria-label="Draft" className="flex w-fit max-w-full gap-1 overflow-x-auto rounded-full bg-foreground/5 p-1 shadow-[inset_0_1px_2px_rgb(15_23_42/8%)]">
      {tabs.map(({ id, href, Icon }) => (
        <Link
          key={id}
          href={href}
          aria-current={active === id ? "page" : undefined}
          className={cn(
            "inline-flex shrink-0 items-center gap-2 rounded-full px-3 py-2 text-sm font-semibold sm:px-4 sm:text-[15px] transition-colors",
            active === id ? "bg-card text-primary shadow-[0_2px_8px_-3px_rgb(15_23_42/25%)]" : "text-muted-foreground hover:text-foreground",
          )}
        >
          <Icon className="hidden size-[18px] sm:block" aria-hidden />
          {labels[id]}
        </Link>
      ))}
    </nav>
  );
}
