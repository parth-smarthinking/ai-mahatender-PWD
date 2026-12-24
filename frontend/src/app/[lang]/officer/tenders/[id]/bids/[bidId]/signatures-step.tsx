import { Loader2, PenLine, Search, TriangleAlert } from "lucide-react";

import { ActionButton } from "@/components/action-button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { RefreshWhile, SignatureBoard } from "@/components/verification/signature-board";
import type { getDictionary } from "@/i18n/dictionaries";
import { fill } from "@/lib/format";
import { findSignatures } from "@/lib/signature-actions";
import { toReview, type SignatureList } from "@/lib/signatures";
import type { ApiDocument } from "@/lib/tenders-api";

/** Step 3: every signature in the bidder's files, for the officer to approve. */
export function SignaturesStep({
  dict,
  fields,
  list,
  documents,
  canDecide,
}: {
  dict: Awaited<ReturnType<typeof getDictionary>>;
  fields: { locale: string; tender_id: string; bid_id: string };
  list: SignatureList;
  documents: ApiDocument[];
  canDecide: boolean;
}) {
  const s = dict.flow.signatures;
  const b = dict.flow.board;
  const running = list.state === "running";
  const total = list.signatures.length;
  const left = toReview(list);
  const search = canDecide && !running && (
      <ActionButton action={findSignatures} fields={fields} label={list.state === "none" ? s.find : s.findAgain}
        variant={list.state === "none" ? "default" : "outline"} size={list.state === "none" ? "lg" : "sm"}
        icon={<Search className="size-4" aria-hidden />} errors={dict.actionErrors} />
    );
  return (
    <div className="space-y-6">
      <RefreshWhile running={running} />
      <Card>
        <CardHeader>
          <CardTitle>{s.title}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-muted-foreground">{s.intro}</p>
          {total > 0 && (
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-base font-semibold" aria-live="polite">{fill(s.count, { total, left })}</p>
              {search}
            </div>
          )}
          {running && (
            <div className="space-y-2" role="status">
              <p className="flex items-center gap-2 text-info"><Loader2 className="size-5 animate-spin" aria-hidden />{fill(s.searching, { n: list.percent })}</p>
              <Progress value={list.percent} aria-label={s.title} />
            </div>
          )}
          {list.state === "failed" && (
            <p role="alert" className="flex items-start gap-2 text-warning"><TriangleAlert className="mt-0.5 size-5 shrink-0" aria-hidden />{s.failed}</p>
          )}
          {list.state === "none" && <p>{s.notYet}</p>}
          {list.state === "done" && total === 0 && <p className="flex items-center gap-2"><PenLine className="size-5" aria-hidden />{s.nobody}</p>}
          {total === 0 && search}
          <p className="rounded-xl bg-warning-soft p-3 text-sm text-warning">{s.limits}</p>
        </CardContent>
      </Card>
      {total > 0 && (
        <SignatureBoard signatures={list.signatures} fields={fields} canDecide={canDecide && !running} labels={s} errors={dict.actionErrors}
          files={Object.fromEntries(documents.map((d) => [d.id, d.original_filename]))}
          pageLabels={{ page: b.bidderPage, previous: b.previous, next: b.next, larger: b.larger, smaller: b.smaller, failed: b.pageFailed }} />
      )}
    </div>
  );
}
