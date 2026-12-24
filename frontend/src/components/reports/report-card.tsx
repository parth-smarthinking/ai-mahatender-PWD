import { FileText } from "lucide-react";

import { Card, CardHeader, CardTitle } from "@/components/ui/card";

import { GenerateReportDialog, type GenerateReportLabels } from "./generate-report-dialog";

export type ReportCardLabels = GenerateReportLabels & {
  cardTitle: string;
  cardHint: string;
};

/**
 * The technical evaluation report: made on request from the tender's results and downloaded
 * as a PDF, to sign and upload to the e-tender portal. Nothing is stored.
 */
export function ReportCard({
  tenderId,
  draft,
  preparedBy,
  labels,
}: {
  tenderId: string;
  draft: boolean;
  preparedBy: string;
  labels: ReportCardLabels;
}) {
  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <CardTitle className="flex items-center gap-2">
            <FileText className="size-5 text-primary" aria-hidden />
            {labels.cardTitle}
          </CardTitle>
          <p className="text-sm text-muted-foreground">{labels.cardHint}</p>
        </div>
        <GenerateReportDialog tenderId={tenderId} preparedBy={preparedBy} draft={draft} labels={labels} />
      </CardHeader>
    </Card>
  );
}
