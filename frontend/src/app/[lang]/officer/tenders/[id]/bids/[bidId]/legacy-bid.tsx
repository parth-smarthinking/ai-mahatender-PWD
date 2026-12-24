import { CheckCheck, FileText, Flag, Info, Lock, TriangleAlert } from "lucide-react";
import { notFound } from "next/navigation";

import { ActionButton } from "@/components/action-button";
import { DocumentUploader } from "@/components/document-uploader";
import { DecisionForm } from "@/components/evaluation/decision-form";
import { ScrollToHash } from "@/components/scroll-to-hash";
import { IdTag, PageHeader } from "@/components/page-header";
import { BidStateBadge, OverallBadge, Pill, ResultBadge } from "@/components/status-badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ValueList } from "@/components/value-list";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getCurrentUser } from "@/lib/auth";
import { getTender } from "@/lib/data";
import { acceptAllClear, finalizeBid } from "@/lib/evaluation-actions";
import { OPEN_BID, TECHNICAL_DOC_TYPES, getBidEvaluation, type ResultStatus } from "@/lib/evaluation-api";
import { fill, formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

/**
 * A bid of a tender whose bids are all evaluated at once, without a confirmed checklist.
 * One bid, criterion by criterion (backend step 7): the system's answer with its reason,
 * the numbers it used and the evidence it read, next to the officer's decision.
 */
export async function LegacyBid({ id, bidId }: { id: string; bidId: string }) {
  const [dict, locale, tender, user, bid] = await Promise.all([
    getDictionary(),
    getLocale(),
    getTender(id),
    getCurrentUser(),
    getBidEvaluation(id, bidId),
  ]);
  if (!tender || !bid) notFound();

  const d = dict.decision;
  const isOfficer = user?.role === "admin" || user?.role === "tender_officer";
  // Decisions are possible only while the tender is under evaluation and the bid is open
  const open = tender.status === "under_evaluation" && OPEN_BID.includes(bid.bid_status);
  const fields = { locale, tender_id: id, bid_id: bid.bid_id };
  const statusLabel: Record<ResultStatus, string> = {
    MET: dict.criterionStatus.met,
    NOT_MET: dict.criterionStatus.not_met,
    UNCLEAR: dict.criterionStatus.unclear,
    NOT_APPLICABLE: dict.verification.notApplicable,
  };
  const clearUndecided = bid.results.filter((r) => r.officer_status === null && r.system_status !== "UNCLEAR").length;

  const codeLinks = (codes: string[]) =>
    codes.length === 0 ? (
      <span className="text-muted-foreground">{d.none}</span>
    ) : (
      <span className="flex flex-wrap gap-1.5">
        {codes.map((code) => (
          <a key={code} href={`#${code}`} className="rounded-md bg-muted px-2 py-0.5 font-mono text-sm font-semibold hover:bg-accent">
            {code}
          </a>
        ))}
      </span>
    );

  return (
    <>
      <PageHeader
        back={{ href: `/${locale}/officer/tenders/${id}/evaluation`, label: d.backToMatrix }}
        eyebrow={
          <>
            <IdTag>{tender.reference}</IdTag>
            <BidStateBadge status={bid.bid_status} label={dict.bidStatus[bid.bid_status]} />
          </>
        }
        title={bid.company}
        actions={
          open && (
            <>
              {clearUndecided > 0 && (
                <ActionButton
                  action={acceptAllClear}
                  fields={fields}
                  label={d.acceptAll}
                  icon={<CheckCheck className="size-5" aria-hidden />}
                  variant="outline"
                  errors={dict.actionErrors}
                />
              )}
              {isOfficer && (
                <ActionButton
                  action={finalizeBid}
                  fields={fields}
                  label={d.finalize}
                  icon={<Flag className="size-5" aria-hidden />}
                  confirm={fill(d.finalizeConfirm, { result: dict.overall[bid.suggested] })}
                  errors={dict.actionErrors}
                />
              )}
            </>
          )
        }
      />

      <ScrollToHash />
      <div className="space-y-6">
        {isOfficer && bid.bid_status !== "withdrawn" && (
          <DocumentUploader tenderId={id} bidId={bidId} labels={dict.upload}
            docTypes={TECHNICAL_DOC_TYPES.map((type) => ({ value: type, label: dict.docTypes[type] }))} />
        )}
        {!open && (
          <p className="flex items-start gap-3 rounded-2xl bg-muted p-4 text-[15px] text-muted-foreground">
            <Lock className="mt-0.5 size-5 shrink-0" aria-hidden />
            {tender.status === "under_evaluation" ? d.closed : dict.liveEval.lockedNote}
          </p>
        )}
        {open && !isOfficer && (
          <p className="flex items-start gap-3 rounded-2xl bg-info-soft p-4 text-[15px] text-info">
            <Info className="mt-0.5 size-5 shrink-0" aria-hidden />
            {d.evaluatorNote}
          </p>
        )}

        {/* Summary */}
        <Card>
          <CardContent className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <p className="mb-1.5 text-sm text-muted-foreground">{dict.liveEval.suggested}</p>
              <OverallBadge status={bid.suggested} label={dict.overall[bid.suggested]} />
            </div>
            <div>
              <p className="mb-1.5 text-sm text-muted-foreground">{d.failing}</p>
              {codeLinks(bid.failing)}
            </div>
            <div>
              <p className="mb-1.5 text-sm text-muted-foreground">{d.unclear}</p>
              {codeLinks(bid.unclear)}
            </div>
            <div>
              <p className="mb-1.5 text-sm text-muted-foreground">{d.undecided}</p>
              {codeLinks(bid.undecided)}
            </div>
          </CardContent>
        </Card>
        {open && (
          <p className="text-sm text-muted-foreground">
            {d.acceptAllHint} {isOfficer && d.finalizeHint} {locale === "mr" && d.englishNote}
          </p>
        )}

        {/* One card per criterion */}
        <ol className="space-y-4">
          {bid.results.map((r) => (
            <li key={r.criterion_id} id={r.code} className="scroll-mt-24">
              <Card
                className={cn(
                  "gap-5 transition-shadow [li:target_&]:ring-2 [li:target_&]:ring-primary",
                  r.system_changed_since_decision && "border-warning",
                )}
              >
                <CardHeader className="gap-3">
                  <div className="flex flex-wrap items-start gap-3">
                    <span className="grid h-9 min-w-11 place-items-center rounded-lg bg-secondary px-2 font-mono text-sm font-bold text-primary">
                      {r.code}
                    </span>
                    <CardTitle className="min-w-0 flex-1 pt-1.5 text-lg leading-snug">{r.title}</CardTitle>
                    <ResultBadge status={r.final_status} label={statusLabel[r.final_status]} />
                  </div>
                  {r.system_changed_since_decision && (
                    <p className="flex items-start gap-2 rounded-xl bg-warning-soft p-3 text-sm text-warning">
                      <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
                      {d.changedWarning}
                    </p>
                  )}
                </CardHeader>
                <CardContent className="space-y-5">
                  {/* System answer next to the officer's */}
                  <div className="grid gap-4 md:grid-cols-2">
                    <div className="space-y-2 rounded-xl bg-muted/60 p-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-sm font-medium text-muted-foreground">{d.system}</span>
                        <ResultBadge status={r.system_status} label={statusLabel[r.system_status]} />
                      </div>
                      <p className="text-[15px]">{r.system_reason}</p>
                    </div>
                    <div className="space-y-2 rounded-xl border p-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-sm font-medium text-muted-foreground">{d.officerBy}</span>
                        {r.officer_status ? (
                          <ResultBadge status={r.officer_status} label={statusLabel[r.officer_status]} />
                        ) : (
                          <Pill tone="neutral" label={d.notDecided} />
                        )}
                      </div>
                      {r.officer_note && <p className="text-[15px] whitespace-pre-line">{r.officer_note}</p>}
                      {r.decided_at && (
                        <p className="text-xs text-muted-foreground">
                          {fill(d.decidedOn, { date: formatDate(r.decided_at.slice(0, 10), locale) })}
                        </p>
                      )}
                    </div>
                  </div>

                  {Object.keys(r.details).length > 0 && (
                    <details className="group/num" open={r.final_status !== "MET"}>
                      <summary className="cursor-pointer text-xs font-semibold tracking-wide text-muted-foreground uppercase">
                        {d.details}
                      </summary>
                      <div className="mt-3 rounded-xl bg-muted/40 p-4">
                        <ValueList values={r.details} locale={locale} names={dict.valueNames} />
                      </div>
                    </details>
                  )}

                  <div>
                    <h3 className="mb-2 text-xs font-semibold tracking-wide text-muted-foreground uppercase">{d.evidence}</h3>
                    {r.evidence.length === 0 ? (
                      <p className="text-sm text-muted-foreground">{d.noEvidence}</p>
                    ) : (
                      <ul className="space-y-2">
                        {r.evidence.map((ev, i) => (
                          <li key={`${ev.document_id}-${ev.field}-${i}`} className="rounded-xl border p-3">
                            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
                              <a
                                href={`/api/documents/${ev.document_id}/download`}
                                target="_blank"
                                rel="noopener"
                                className="inline-flex items-center gap-1.5 font-medium text-primary hover:underline"
                              >
                                <FileText className="size-4" aria-hidden />
                                {ev.filename}
                              </a>
                              {ev.page !== null && <span className="text-muted-foreground">{fill(d.page, { n: ev.page })}</span>}
                              <span className="text-muted-foreground">
                                {dict.fieldNames[ev.field as keyof typeof dict.fieldNames] ?? ev.field}
                              </span>
                              {ev.confidence !== null && (
                                <span className="ml-auto text-xs text-muted-foreground tabular-nums">
                                  {dict.common.confidence} {Math.round(ev.confidence * 100)}%
                                </span>
                              )}
                            </div>
                            {ev.quote && (
                              <blockquote className="mt-2 border-l-4 border-primary/30 pl-3 font-mono text-[13px] whitespace-pre-line text-muted-foreground">
                                {ev.quote}
                              </blockquote>
                            )}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>

                  {open && (
                    <div className="border-t pt-4">
                      <DecisionForm
                        fields={{ ...fields, criterion_id: r.criterion_id }}
                        systemStatus={r.system_status}
                        officerStatus={r.officer_status}
                        officerNote={r.officer_note}
                        labels={{ ...d, cancel: dict.common.cancel }}
                        statusLabels={statusLabel}
                        errors={dict.actionErrors}
                      />
                    </div>
                  )}
                </CardContent>
              </Card>
            </li>
          ))}
        </ol>
      </div>
    </>
  );
}
