import { Check } from "lucide-react";
import Link from "next/link";

import { cn } from "@/lib/utils";

export type Step = "upload" | "checklist" | "signatures" | "results";

/** "1 Upload - 2 Checklist - 3 Signatures - 4 Results". A step that can't be opened yet is plain text. */
export function StepBar({
  label,
  steps,
  current,
}: {
  label: string;
  steps: { id: Step; label: string; href?: string; done: boolean }[];
  current: Step;
}) {
  return (
    <nav aria-label={label} className="mb-6">
      <ol className="grid grid-cols-2 sm:grid-cols-4 gap-2 [&>li]:min-w-0">
        {steps.map((step, i) => {
          const active = step.id === current;
          const content = (
            <>
              <span
                className={cn(
                  "grid size-8 shrink-0 place-items-center rounded-full border-2 text-sm font-bold",
                  active && "border-primary bg-primary text-primary-foreground",
                  !active && step.done && "border-success bg-success-soft text-success",
                )}
              >
                {!active && step.done ? <Check className="size-4" aria-hidden /> : i + 1}
              </span>
              <span className={cn("text-sm sm:text-base", active && "font-semibold")}>{step.label}</span>
            </>
          );
          const box = cn(
            "flex h-full flex-col items-center gap-1 rounded-xl border bg-card p-2 text-center sm:flex-row sm:gap-2 sm:p-3 sm:text-left",
            active ? "border-primary" : "text-muted-foreground",
          );
          return (
            <li key={step.id} aria-current={active ? "step" : undefined}>
              {step.href && !active ? (
                <Link href={step.href} className={cn(box, "hover:bg-accent")}>
                  {content}
                </Link>
              ) : (
                <div className={box}>{content}</div>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
