import { AlertTriangle, CircleCheck, FileText, Info } from "lucide-react";

import type { NitReadResult } from "@/lib/evaluation-api";
import { fill } from "@/lib/format";

/**
 * What the AI found when it read the NIT. Mismatches come first and stand out: the NIT says
 * one thing and the tender record another (for example the estimated cost). The record is
 * NOT changed automatically: a person entered it, so a person decides which one is right.
 */
export function NitSummary({
  result,
  labels,
}: {
  result: NitReadResult;
  labels: {
    doneTitle: string;
    doneText: string;
    mismatchTitle: string;
    mismatchHint: string;
    verifyTitle: string;
    notInNitTitle: string;
    issuesTitle: string;
    englishNote: string;
  };
}) {
  return (
    <section className="space-y-3" aria-label={labels.doneTitle}>
      {result.mismatches.length > 0 && (
        <div role="alert" className="space-y-2 rounded-2xl border-2 border-danger/40 bg-danger-soft p-5 text-danger">
          <p className="flex items-center gap-2 text-base font-semibold">
            <AlertTriangle className="size-5" aria-hidden />
            {labels.mismatchTitle}
          </p>
          <ul className="list-disc space-y-1 pl-9 text-[15px]">
            {result.mismatches.map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
          <p className="pl-7 text-sm">{labels.mismatchHint}</p>
        </div>
      )}

      <div className="space-y-4 rounded-2xl bg-success-soft p-5">
        <p className="flex items-center gap-2 font-semibold text-success">
          <CircleCheck className="size-5" aria-hidden />
          {labels.doneTitle}
        </p>
        <p className="text-[15px]">{fill(labels.doneText, { n: result.criteria.length })}</p>
        <div className="grid gap-4 md:grid-cols-3">
          {result.needs_verification.length > 0 && (
            <div>
              <p className="mb-1.5 text-sm font-medium text-warning">{labels.verifyTitle}</p>
              <div className="flex flex-wrap gap-1.5">
                {result.needs_verification.map((code) => (
                  <a key={code} href={`#${code}`} className="rounded-md bg-card px-2 py-0.5 font-mono text-sm font-semibold hover:bg-accent">
                    {code}
                  </a>
                ))}
              </div>
            </div>
          )}
          {result.not_in_nit.length > 0 && (
            <div className="md:col-span-2">
              <p className="mb-1.5 text-sm font-medium text-muted-foreground">{labels.notInNitTitle}</p>
              <ul className="space-y-0.5 text-sm">
                {result.not_in_nit.map((line) => (
                  <li key={line} className="flex items-start gap-1.5">
                    <FileText className="mt-0.5 size-3.5 shrink-0 text-muted-foreground" aria-hidden />
                    {line}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
        {result.issues.length > 0 && (
          <div>
            <p className="mb-1 text-sm font-medium text-muted-foreground">{labels.issuesTitle}</p>
            <ul className="list-disc space-y-0.5 pl-5 text-sm text-muted-foreground">
              {result.issues.map((i) => (
                <li key={i}>{i}</li>
              ))}
            </ul>
          </div>
        )}
        <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <Info className="size-3.5" aria-hidden />
          {labels.englishNote}
        </p>
      </div>
    </section>
  );
}
