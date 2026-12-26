import Link from "next/link";

import { DraftIcon } from "./icons";

export interface StepItem {
  title: string;
  done: boolean; // none of its fields has an error
  problem: boolean; // an error on a value the officer already gave (e.g. EMD above the cost)
  reachable: boolean; // every step before it is done (or it is behind the current one)
}

/**
 * The steps of the form, 01 02 03 ... and the review: done (tick), now (dot), needs a fix
 * (mark), or later. The words for it are there for screen readers. A step can be opened once
 * all the steps before it are done.
 */
export function Stepper({
  steps,
  current,
  href,
  labels,
}: {
  steps: StepItem[];
  current: number; // 1-based; the last one is the review
  href: (n: number) => string;
  labels: { title: string; done: string; problem: string };
}) {
  return (
    <ol aria-label={labels.title} className="dr-steps">
      {steps.map((s, i) => {
        const n = i + 1;
        const last = n === steps.length;
        const state = n === current ? "now" : s.problem ? "fix" : s.done ? "done" : last && !s.reachable ? "off" : "later";
        const inner = (
          <>
            <b>
              {String(n).padStart(2, "0")}
              {state === "done" && <DraftIcon name="tick" size={0.875} />}
              {state === "fix" && <DraftIcon name="warning" size={0.875} />}
              {state === "now" && <i aria-hidden />}
            </b>
            <span>
              {s.title}
              {(state === "done" || state === "fix") && <span className="sr-only"> ({state === "fix" ? labels.problem : labels.done})</span>}
            </span>
          </>
        );
        return (
          <li key={s.title}>
            {s.reachable && state !== "now" ? (
              <Link href={href(n)} className="dr-step" data-state={state}>
                {inner}
              </Link>
            ) : (
              <span aria-current={state === "now" ? "step" : undefined} className="dr-step" data-state={state}>
                {inner}
              </span>
            )}
          </li>
        );
      })}
    </ol>
  );
}
