import { FileText } from "lucide-react";

import type { NitEvidence as Evidence } from "@/lib/evaluation-api";
import { fill } from "@/lib/format";

/** "From the NIT, page 4: '…'" with the AI's confidence and which values kept the template's. */
export function NitEvidence({
  evidence,
  paramNames,
  labels,
}: {
  evidence: Evidence;
  paramNames: Record<string, string>;
  labels: { fromNit: string; fromNitPage: string; confidence: string; valuesFromNit: string; keptTemplate: string };
}) {
  const names = (keys: string[]) => keys.map((k) => paramNames[k] ?? k).join(", ");
  return (
    <div className="space-y-2 rounded-xl border border-info/30 bg-info-soft/50 p-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
        <a
          href={`/api/documents/${evidence.document_id}/download`}
          target="_blank"
          rel="noopener"
          className="inline-flex items-center gap-1.5 font-medium text-info hover:underline"
        >
          <FileText className="size-4" aria-hidden />
          {evidence.page ? fill(labels.fromNitPage, { n: evidence.page }) : labels.fromNit}
        </a>
        {evidence.confidence !== null && (
          <span className="ml-auto text-xs text-muted-foreground tabular-nums">
            {labels.confidence} {Math.round(evidence.confidence * 100)}%
          </span>
        )}
      </div>
      {evidence.quote && (
        <blockquote className="border-l-4 border-info/40 pl-3 text-[14px] whitespace-pre-line text-muted-foreground">
          “{evidence.quote}”
        </blockquote>
      )}
      {evidence.from_nit.length > 0 && (
        <p className="text-sm">
          <span className="text-muted-foreground">{labels.valuesFromNit}:</span> {names(evidence.from_nit)}
        </p>
      )}
      {evidence.from_template.length > 0 && (
        <p className="text-sm text-warning">
          {labels.keptTemplate}: {names(evidence.from_template)}
        </p>
      )}
    </div>
  );
}
