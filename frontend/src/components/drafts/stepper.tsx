import { AlertCircle, Check } from "lucide-react";
import Link from "next/link";

import { cn } from "@/lib/utils";

export interface StepItem {
  title: string;
  done: boolean; // none of its fields has an error
  problem: boolean; // an error on a value the officer already gave (e.g. EMD above the cost)
  reachable: boolean; // every step before it is done (or it is behind the current one)
}

/**
 * "Step 2 of 5" as a numbered strip: 01 02 03 ... with a thick bar above each, indigo for
 * the current step, ink when done (with a tick), red when a value needs
 * a fix (with a mark, and the word for screen readers: never colour alone). The titles show
 * on wide screens; a step can be opened once all the steps before it are done.
 */
export function Stepper({
  steps,
  current,
  href,
  labels,
}: {
  steps: StepItem[];
  current: number; // 1-based; steps.length + 1 is the review
  href: (n: number) => string;
  labels: { title: string; done: string; problem: string };
}) {
  return (
    <nav aria-label={labels.title} className="mb-5">
      <ol className="grid auto-cols-fr grid-flow-col gap-1.5 sm:gap-3">
        {steps.map((s, i) => {
          const n = i + 1;
          const isCurrent = n === current;
          const inner = (
            <>
              <span className="flex items-center gap-1.5">
                <span className="figures font-mono text-[13px] font-semibold">{String(n).padStart(2, "0")}</span>
                {!isCurrent && s.problem ? (
                  <AlertCircle className="size-3.5 text-danger" aria-hidden />
                ) : !isCurrent && s.done ? (
                  <Check className="size-3.5 text-success" aria-hidden />
                ) : null}
              </span>
              <span className="sr-only text-[13px] leading-snug xl:not-sr-only xl:line-clamp-2">{s.title}</span>
              <span className="sr-only">{s.problem ? ` (${labels.problem})` : s.done ? ` (${labels.done})` : ""}</span>
            </>
          );
          const cls = cn(
            "flex min-w-0 flex-col gap-0.5 rounded-t-sm border-t-[3px] pt-1.5 transition-colors duration-150",
            isCurrent
              ? "border-brand-accent text-foreground"
              : s.problem
                ? "border-danger text-danger"
                : s.done
                  ? "border-primary text-foreground/80"
                  : "border-rule text-muted-foreground",
          );
          return (
            <li key={s.title} className="min-w-0">
              {s.reachable && !isCurrent ? (
                <Link href={href(n)} className={cn(cls, "hover:text-foreground")}>
                  {inner}
                </Link>
              ) : (
                <span aria-current={isCurrent ? "step" : undefined} className={cn(cls, !s.reachable && "opacity-55")}>
                  {inner}
                </span>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
