import {
  AlertTriangle,
  ArrowRight,
  ChevronDown,
  Info,
  Lock,
  Pencil,
  RotateCcw,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ActionButton } from "@/components/action-button";
import {
  AddCriterionForm,
  EditCriterionForm,
} from "@/components/criteria/criterion-forms";
import { NitEvidence } from "@/components/criteria/nit-evidence";
import { NitReader } from "@/components/criteria/nit-reader";
import { NitSummary } from "@/components/criteria/nit-summary";
import { Pill } from "@/components/status-badge";
import { TenderHeader } from "@/components/tender-header";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { ValueList } from "@/components/value-list";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getCurrentUser } from "@/lib/auth";
import { getTender } from "@/lib/data";
import { applyTemplate, confirmChecklist, deleteCriterion, prepareChecklist } from "@/lib/evaluation-actions";
import {
  CRITERIA_EDITABLE,
  TECHNICAL_DOC_TYPES,
  PARAM_KINDS,
  getJob,
  getChecklist,
  listCriteria,
  listTemplates,
  type NitReadResult,
} from "@/lib/evaluation-api";
import { isUuid, listDocuments } from "@/lib/tenders-api";
import { checkTitle } from "@/lib/check-title";
import { pageLink } from "@/lib/page-link";
import { fill } from "@/lib/format";

export async function generateMetadata() {
  return { title: (await getDictionary()).criteria.title };
}

/**
 * The rules bidders are judged by (backend step 6). Officers start from the department's
 * template and adjust values; once evaluation starts the backend locks them (409).
 */
export default async function CriteriaPage({
  params,
  searchParams,
}: PageProps<"/[lang]/officer/tenders/[id]/criteria">) {
  const { id } = await params;
  // ?nit_job=<id>: set after the AI has read the NIT, so we can show what it found
  const nitJobId = (await searchParams).nit_job;
  const [dict, locale, tender, user] = await Promise.all([
    getDictionary(),
    getLocale(),
    getTender(id),
    getCurrentUser(),
  ]);
  if (!tender) notFound();
  const [criteria, templates, documents, nitJob, checklist] = await Promise.all([
    listCriteria(id),
    listTemplates(),
    listDocuments(id),
    typeof nitJobId === "string" && isUuid(nitJobId)
      ? getJob<NitReadResult>(nitJobId)
      : undefined,
    getChecklist(id),
  ]);
  const nitResult =
    nitJob?.kind === "tender.criteria_from_nit" && nitJob.status === "succeeded"
      ? nitJob.result
      : null;
  const hasNit = documents.some((d) => !d.bid_id && d.doc_type === "nit");

  const c = dict.criteria;
  const v = dict.verification;
  const base = `/${locale}/officer/tenders/${id}`;
  const isOfficer = user?.role === "admin" || user?.role === "tender_officer";
  const locked = !CRITERIA_EDITABLE.includes(tender.status);
  const canEdit = isOfficer && !locked;
  const checklistReady = checklist?.sources_current === true;
  const template = templates[0]; // pilot: one template (PWD Electrical)
  const fields = { locale, tender_id: id };
  const docLabel = (t: string) =>
    t in dict.docTypes ? dict.docTypes[t as keyof typeof dict.docTypes] : t;
  const methodLabel = (m: string) => c.method[m as keyof typeof c.method] ?? m;
  const sourceLabel = (s: string) => c.source[s as keyof typeof c.source] ?? s;
  const names = dict.flow.checkNames;
  const sourceFields = {
    labels: dict.verification,
    sources: documents.filter((d) => !d.bid_id && ["nit", "dtp", "corrigendum"].includes(d.doc_type ?? ""))
      .map((d) => ({ id: d.id, name: d.original_filename })),
  };

  // "Upload the NIT first" only while there is nothing yet to read the criteria from
  const showNit = hasNit || (!checklist && sourceFields.sources.length === 0);

  return (
    <>
      <TenderHeader
        tender={tender}
        locale={locale}
        active="criteria"
        showEvaluation={locked && !checklist}
        labels={{
          back: dict.nav.tenders,
          status: dict.tenderStatus[tender.status],
          tabs: dict.tabs,
        }}
      />

      <div className="space-y-6">
        <Card>
          <CardHeader>
            <CardTitle>{v.checklist}</CardTitle>
            <CardDescription>
              {checklistReady ? fill(v.version, { n: checklist.version }) : v.reviewChecklist}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <ul className="space-y-1 text-sm">
              {sourceFields.sources.map((source) => (
                <li key={source.id}><a className="text-primary underline" href={`/api/documents/${source.id}/download?view=1`} target="_blank" rel="noopener">{source.name}</a></li>
              ))}
            </ul>
            {checklist && !checklistReady && <p className="text-sm text-warning">{v.sourcesChanged}</p>}
            {checklistReady && canEdit && (
              <Button asChild><Link href={base}>{dict.flow.allBidders}</Link></Button>
            )}
            {canEdit && criteria.length === 0 && (
              <ActionButton action={prepareChecklist} fields={fields}
                label={v.prepareChecklist} errors={dict.actionErrors} />
            )}
            {canEdit && <Link className="block text-sm text-primary underline" href={`${base}?view=documents`}>{dict.tenderDetail.tenderDocs}</Link>}
          </CardContent>
        </Card>
        {locked && (
          <div className="flex flex-col gap-4 rounded-2xl bg-info-soft p-4 text-info sm:flex-row sm:items-center sm:justify-between">
            <p className="flex items-start gap-3 text-[15px]">
              <Lock className="mt-0.5 size-5 shrink-0" aria-hidden />
              {c.locked}
            </p>
            <Button asChild variant="outline" className="shrink-0">
              <Link href={`/${locale}/officer/tenders/${id}/evaluation`}>
                {c.goEvaluate}
                <ArrowRight className="size-4" aria-hidden />
              </Link>
            </Button>
          </div>
        )}
        {!isOfficer && !locked && (
          <p className="flex items-start gap-3 rounded-2xl bg-muted p-4 text-[15px] text-muted-foreground">
            <Info className="mt-0.5 size-5 shrink-0" aria-hidden />
            {c.readOnly}
          </p>
        )}

        {nitResult && (
          <NitSummary
            result={nitResult}
            labels={{ ...dict.nitRead, englishNote: dict.aiDoc.englishNote }}
          />
        )}

        {canEdit && (template || showNit) && (
          <details className="rounded-xl border bg-card p-4">
            <summary className="cursor-pointer text-sm font-medium">{v.checklistTools}</summary>
            <div className="space-y-4 pt-3">
              {template && (
                <ActionButton action={applyTemplate}
                  fields={{ ...fields, replace: criteria.length ? "true" : "false" }}
                  label={criteria.length ? c.replaceTemplate : c.applyTemplate}
                  icon={<RotateCcw className="size-5" aria-hidden />}
                  variant="outline" confirm={criteria.length ? c.replaceConfirm : undefined} danger
                  errors={dict.actionErrors} />
              )}
              {showNit && <Card className="gap-4 border-info/30">
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-lg">
                    <Sparkles className="size-5 text-info" aria-hidden />
                    {dict.nitRead.title}
                  </CardTitle>
                  <CardDescription className="text-[15px]">
                    {hasNit ? dict.nitRead.hint : dict.nitRead.noNit}
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  {hasNit ? (
                    <NitReader
                      locale={locale}
                      tenderId={id}
                      hasCriteria={criteria.length > 0}
                      labels={dict.nitRead}
                      errors={dict.actionErrors}
                    />
                  ) : (
                    <Button asChild variant="outline">
                      <Link href={`${base}?view=documents`}>
                        <Upload className="size-4" aria-hidden />
                        {dict.nitRead.uploadNit}
                      </Link>
                    </Button>
                  )}
                </CardContent>
              </Card>}
            </div>
          </details>
        )}

        {criteria.length > 0 && (
          <ol className="divide-y rounded-2xl border bg-card">
            {criteria.map((cr) => (
              <li key={cr.id} id={cr.code} className="scroll-mt-24">
                <div className="space-y-2 p-4 sm:px-5">
                  <h3 className="font-semibold">{checkTitle(cr, names, locale)}</h3>
                  {cr.rule_text && <p className="text-sm text-muted-foreground">{cr.rule_text}</p>}
                  {cr.clause && (
                    <a className="inline-block text-sm font-medium text-primary underline" target="_blank" rel="noopener"
                      href={pageLink(locale, id, cr.clause, [cr.nit_evidence?.page === cr.clause.page ? cr.nit_evidence.quote : null])}>
                      {cr.clause.reference} · {fill(dict.decision.page, { n: cr.clause.page })}
                    </a>
                  )}
                  <details className="rounded-lg bg-muted/40 p-3">
                    <summary className="cursor-pointer text-sm font-medium">{v.checkDetails}</summary>
                    <div className="mt-3 space-y-4">
                      <div className="flex flex-wrap gap-2">
                        <Pill tone="neutral" label={methodLabel(cr.method)} />
                        <Pill
                          tone={cr.source === "template" ? "neutral" : "info"}
                          Icon={cr.source === "nit_ai" ? Sparkles : undefined}
                          label={sourceLabel(cr.source)}
                        />
                        {cr.needs_verification && (
                          <Pill
                            tone="warning"
                            Icon={AlertTriangle}
                            label={c.needsVerification}
                          />
                        )}
                      </div>
                      {cr.needs_verification && (
                        <p className="text-sm text-warning">
                          {cr.source === "nit_ai"
                            ? dict.nitRead.verifyHint
                            : c.needsVerificationHint}
                        </p>
                      )}
                      {cr.nit_evidence && (
                        <NitEvidence
                          evidence={cr.nit_evidence}
                          paramNames={dict.paramNames}
                          labels={{
                            ...dict.nitRead,
                            confidence: dict.common.confidence,
                          }}
                        />
                      )}

                      {/* Only rule-checked criteria have limits; a custom one is judged by hand */}
                      {cr.check && (
                        <div>
                          <h3 className="mb-2 text-xs font-semibold tracking-wide text-muted-foreground uppercase">
                            {c.limits}
                          </h3>
                          {Object.keys(cr.thresholds).length > 0 ? (
                            <div className="rounded-xl bg-muted/60 p-4">
                              <ValueList
                                values={cr.thresholds}
                                locale={locale}
                                names={dict.valueNames}
                              />
                            </div>
                          ) : (
                            <p className="text-[15px] text-muted-foreground">
                              {c.noLimits}
                            </p>
                          )}
                        </div>
                      )}

                      {cr.warnings.length > 0 && (
                        <ul className="space-y-1.5 rounded-xl bg-warning-soft p-3 text-sm text-warning">
                          {cr.warnings.map((w) => (
                            <li key={w} className="flex items-start gap-2">
                              <AlertTriangle
                                className="mt-0.5 size-4 shrink-0"
                                aria-hidden
                              />
                              {w}
                            </li>
                          ))}
                        </ul>
                      )}

                      <div className="grid gap-4 md:grid-cols-2">
                        {cr.evidence_doc_types.length > 0 && (
                          <div>
                            <h3 className="mb-2 text-xs font-semibold tracking-wide text-muted-foreground uppercase">
                              {c.evidence}
                            </h3>
                            <div className="flex flex-wrap gap-2">
                              {cr.evidence_doc_types.map((t) => (
                                <Pill key={t} tone="info" label={docLabel(t)} />
                              ))}
                            </div>
                          </div>
                        )}
                      </div>

                      {canEdit && (
                        <details className="group/edit rounded-xl border">
                          <summary className="flex cursor-pointer list-none items-center gap-2 px-4 py-3 font-medium [&::-webkit-details-marker]:hidden">
                            <Pencil className="size-4" aria-hidden />
                            {c.edit}
                            <ChevronDown
                              className="ml-auto size-5 text-muted-foreground transition-transform group-open/edit:rotate-180"
                              aria-hidden
                            />
                          </summary>
                          <div className="space-y-5 border-t p-4">
                            <EditCriterionForm
                              locale={locale}
                              tenderId={id}
                              criterion={cr}
                              paramKinds={PARAM_KINDS}
                              paramNames={dict.paramNames}
                              labels={c}
                              errors={dict.actionErrors}
                              sourceFields={sourceFields}
                            />
                            <div className="border-t pt-4">
                              <ActionButton
                                action={deleteCriterion}
                                fields={{ ...fields, criterion_id: cr.id }}
                                label={`${c.delete} ${cr.code}`}
                                icon={<Trash2 className="size-5" aria-hidden />}
                                variant="outline"
                                size="default"
                                confirm={fill(c.deleteConfirm, { code: cr.code })} danger
                                errors={dict.actionErrors}
                              />
                            </div>
                          </div>
                        </details>
                      )}
                    </div>
                  </details>
                </div>
              </li>
            ))}
          </ol>
        )}

        {canEdit && criteria.length > 0 && (
          <details className="rounded-xl border bg-card">
            <summary className="cursor-pointer p-4 font-medium">{c.addTitle}</summary>
            <Card className="max-w-3xl rounded-none border-0 shadow-none">
              <CardHeader>
                <CardDescription className="text-[15px]">
                  {c.addHint}
                </CardDescription>
              </CardHeader>
              <CardContent>
                <AddCriterionForm
                  locale={locale}
                  tenderId={id}
                  docTypes={TECHNICAL_DOC_TYPES.map((t) => ({
                    value: t,
                    label: docLabel(t),
                  }))}
                  labels={c}
                  errors={dict.actionErrors}
                  sourceFields={sourceFields}
                  documentCheckLabel={dict.verification.documentCheck}
                />
              </CardContent>
            </Card>
          </details>
        )}
        {canEdit && criteria.length > 0 && (
          <Card>
            <CardContent className="space-y-3">
              <ActionButton action={confirmChecklist} fields={fields} label={checklistReady ? v.confirmChanges : v.confirmChecklist}
                errors={dict.actionErrors}>
                <div className="mb-3 max-w-xs space-y-1">
                  <Label htmlFor="verification-closing">{v.bidClosing}</Label>
                  <Input name="closing" id="verification-closing" type="datetime-local"
                    defaultValue={tender.bidEndInput ?? ""} />
                </div>
              </ActionButton>
            </CardContent>
          </Card>
        )}
      </div>
    </>
  );
}
