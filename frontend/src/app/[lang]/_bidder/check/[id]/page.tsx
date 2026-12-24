import { CircleAlert, CircleCheck, CircleX, FileText, Loader2, Lock, RefreshCw, Trash2, type LucideIcon } from "lucide-react";
import { notFound } from "next/navigation";

import { ActionButton } from "@/components/action-button";
import { IdTag, PageHeader } from "@/components/page-header";
import { AutoRun } from "@/components/precheck/auto-run";
import { PrecheckUploader } from "@/components/precheck/precheck-uploader";
import { Pill, ResultBadge } from "@/components/status-badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { removePrecheckFile, runPrecheck } from "@/lib/bidder-actions";
import { getPrecheck, getPublishedTender, type Overall } from "@/lib/bidder-api";
import { EVIDENCE_DOC_TYPES } from "@/lib/evaluation-api";
import { fill } from "@/lib/format";
import { isUuid } from "@/lib/tenders-api";
import { cn } from "@/lib/utils";

// Plain type while parked: PageProps<"/[lang]/bidder/..."> only exists for live routes.
type IdParams = { params: Promise<{ lang: string; id: string }> };


export async function generateMetadata() {
  return { title: (await getDictionary()).bidderCheck.title };
}

const overallStyle: Record<Overall, [LucideIcon, string]> = {
  READY: [CircleCheck, "bg-success-soft text-success border-success/30"],
  CHECK_NEEDED: [CircleAlert, "bg-warning-soft text-warning border-warning/30"],
  FIX_NEEDED: [CircleX, "bg-danger-soft text-danger border-danger/30"],
  STILL_READING: [Loader2, "bg-info-soft text-info border-info/30"],
};

/**
 * The bidder's private pre-submission check (feature B): upload the bid documents, and the
 * same AI reading and rules the officer will use say what passes, what fails and what to fix.
 */
export default async function PrecheckPage({ params }: IdParams) {
  const { id } = await params;
  if (!isUuid(id)) notFound();
  const [dict, locale, precheck] = await Promise.all([getDictionary(), getLocale(), getPrecheck(id)]);
  if (!precheck) notFound();
  const tender = await getPublishedTender(precheck.tender_id);

  const p = dict.precheck;
  const result = precheck.result;
  const fields = { locale, precheck_id: precheck.id };
  const docLabel = (t: string | null) =>
    t && t in dict.docTypes ? dict.docTypes[t as keyof typeof dict.docTypes] : (t ?? p.unknownType);
  const flagText = (code: string, advice: string) =>
    locale === "en" ? advice : (p.flags[code as keyof typeof p.flags] ?? advice);

  // Run again by itself while files are being read, or if files changed since the last run
  const checkedIds = new Set((result.documents ?? []).map((d) => d.document_id));
  const stale = precheck.files.some((f) => !checkedIds.has(f.document_id)) || precheck.files.length !== checkedIds.size;
  const reading = precheck.files.some((f) => f.status === "uploaded" || f.status === "processing");
  const autoRun = precheck.files.length > 0 && (reading || stale || result.overall === "STILL_READING");
  const flagsByDoc = new Map((result.documents ?? []).map((d) => [d.document_id, d.flags]));
  const overall = result.overall;

  const fileStatus = (status: string) =>
    status === "processed" ? p.fileRead : status === "failed" ? p.fileFailed : p.fileReading;

  return (
    <>
      <PageHeader
        back={{ href: `/${locale}/bidder/check`, label: dict.bidderCheck.title }}
        eyebrow={<IdTag>{precheck.tender_reference}</IdTag>}
        title={tender?.title ?? precheck.tender_reference}
        description={p.subtitle}
      />

      <div className="space-y-6">
        <p className="flex items-start gap-3 rounded-2xl bg-muted p-4 text-[15px] text-muted-foreground">
          <Lock className="mt-0.5 size-5 shrink-0" aria-hidden />
          {p.private}
        </p>

        {/* The answer first */}
        {overall ? (
          (() => {
            const [Icon, colours] = overallStyle[overall];
            return (
              <div role="status" className={cn("space-y-2 rounded-2xl border-2 p-5", colours)}>
                <p className="flex items-center gap-2 text-lg font-semibold">
                  <Icon className={cn("size-6", overall === "STILL_READING" && "animate-spin")} aria-hidden />
                  {p.overall[overall]}
                </p>
                <p className="text-[15px]">{p.overallHint[overall]}</p>
                {overall === "STILL_READING" && (result.still_reading?.length ?? 0) > 0 && (
                  <p className="text-sm">
                    {p.stillReading}: {result.still_reading!.join(", ")}
                  </p>
                )}
              </div>
            );
          })()
        ) : (
          <p className="rounded-2xl border-2 border-dashed p-5 text-[15px] text-muted-foreground">{p.notRunYet}</p>
        )}
        <AutoRun key={`${precheck.checked_at}-${precheck.files.length}`} active={autoRun} fields={fields} label={p.autoRun} />

        <div className="grid gap-6 lg:grid-cols-5">
          {/* Files */}
          <Card className="h-fit lg:col-span-2">
            <CardHeader>
              <CardTitle>{p.filesTitle}</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <PrecheckUploader
                precheckId={precheck.id}
                docTypes={EVIDENCE_DOC_TYPES.map((t) => ({ value: t, label: docLabel(t) }))}
                labels={p.upload}
              />
              {precheck.files.length === 0 ? (
                <p className="text-sm text-muted-foreground">{p.noFiles}</p>
              ) : (
                <ul className="divide-y">
                  {precheck.files.map((f) => {
                    const flags = flagsByDoc.get(f.document_id) ?? [];
                    return (
                      <li key={f.document_id} className="space-y-2 py-3">
                        <div className="flex items-start gap-3">
                          <FileText className="mt-0.5 size-5 shrink-0 text-muted-foreground" aria-hidden />
                          <div className="min-w-0 flex-1">
                            <p className="font-medium break-words">{docLabel(f.doc_type)}</p>
                            <p className="font-mono text-xs break-all text-muted-foreground">{f.filename}</p>
                          </div>
                          <Pill
                            tone={f.status === "processed" ? (flags.length ? "warning" : "success") : f.status === "failed" ? "danger" : "info"}
                            label={f.status === "processed" && flags.length ? fill(p.problems, { n: flags.length }) : fileStatus(f.status)}
                          />
                        </div>
                        {flags.length > 0 && (
                          <ul className="space-y-1.5 pl-8">
                            {flags.map((fl) => (
                              <li key={fl.code} className="flex items-start gap-2 rounded-lg bg-warning-soft p-2.5 text-sm text-warning">
                                <CircleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
                                {flagText(fl.code, fl.advice)}
                              </li>
                            ))}
                          </ul>
                        )}
                        <div className="pl-8">
                          <ActionButton
                            action={removePrecheckFile}
                            fields={{ ...fields, document_id: f.document_id }}
                            label={p.remove}
                            icon={<Trash2 className="size-4" aria-hidden />}
                            variant="ghost"
                            size="sm"
                            confirm={fill(p.removeConfirm, { name: f.filename })} danger
                            errors={dict.actionErrors}
                          />
                        </div>
                      </li>
                    );
                  })}
                </ul>
              )}
              {(result.missing_documents?.length ?? 0) > 0 && (
                <div className="rounded-xl bg-danger-soft p-4 text-danger">
                  <p className="mb-2 text-sm font-semibold">{p.missingTitle}</p>
                  <ul className="list-disc space-y-0.5 pl-5 text-sm">
                    {result.missing_documents!.map((t) => (
                      <li key={t}>{docLabel(t)}</li>
                    ))}
                  </ul>
                </div>
              )}
              {precheck.files.length > 0 && (
                <ActionButton
                  action={runPrecheck}
                  fields={fields}
                  label={p.checkNow}
                  icon={<RefreshCw className="size-5" aria-hidden />}
                  variant="outline"
                  errors={dict.actionErrors}
                />
              )}
            </CardContent>
          </Card>

          {/* Checklist */}
          <section className="space-y-4 lg:col-span-3">
            <h2 className="text-xl font-semibold">{p.checklistTitle}</h2>
            {result.criteria_source === "template" && <p className="text-sm text-muted-foreground">{p.templateNote}</p>}
            {(result.criteria ?? []).length === 0 ? (
              <p className="text-muted-foreground">{p.checklistEmpty}</p>
            ) : (
              <ol className="space-y-3">
                {result.criteria!.map((c) => {
                  const known = c.status === "MET" || c.status === "NOT_MET" || c.status === "UNCLEAR";
                  return (
                    <li key={c.code} className="space-y-2 rounded-2xl border bg-card p-4 shadow-xs">
                      <div className="flex flex-wrap items-start gap-3">
                        <span className="grid h-8 min-w-10 place-items-center rounded-lg bg-secondary px-2 font-mono text-sm font-bold text-primary">
                          {c.code}
                        </span>
                        <p className="min-w-0 flex-1 pt-1 font-medium">{c.title}</p>
                        {known ? (
                          <ResultBadge
                            status={c.status as "MET" | "NOT_MET" | "UNCLEAR"}
                            label={dict.criterionStatus[c.status.toLowerCase() as "met" | "not_met" | "unclear"]}
                          />
                        ) : (
                          <Pill tone="neutral" label={c.status} />
                        )}
                      </div>
                      <p className="text-[15px] text-muted-foreground">{c.reason}</p>
                      {c.evidence.length > 0 && (
                        <ul className="space-y-1.5">
                          {c.evidence.map((ev, i) => (
                            <li key={`${ev.document_id}-${i}`} className="rounded-lg bg-muted/60 p-2.5 text-sm">
                              <span className="font-medium">{ev.filename}</span>
                              {ev.page ? <span className="text-muted-foreground"> · {fill(dict.decision.page, { n: ev.page })}</span> : null}
                              {ev.quote && <span className="mt-1 block font-mono text-[13px] whitespace-pre-line text-muted-foreground">{ev.quote}</span>}
                            </li>
                          ))}
                        </ul>
                      )}
                    </li>
                  );
                })}
              </ol>
            )}
            {locale === "mr" && <p className="text-xs text-muted-foreground">{dict.decision.englishNote}</p>}
          </section>
        </div>
      </div>
    </>
  );
}
