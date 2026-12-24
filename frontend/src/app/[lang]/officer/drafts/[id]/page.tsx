import { AlertTriangle, FileStack, HelpCircle, Landmark } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ActionButton } from "@/components/action-button";
import { DocumentStack } from "@/components/drafts/document-stack";
import { draftName, draftTone, stackFor, toFormFields, textOf } from "@/components/drafts/draft-meta";
import { DraftFieldsForm } from "@/components/drafts/draft-fields-form";
import { DraftTabs } from "@/components/drafts/draft-tabs";
import { GenerateForm } from "@/components/drafts/generate-form";
import { VersionPanel } from "@/components/drafts/version-panel";
import { IdTag, PageHeader } from "@/components/page-header";
import { Pill } from "@/components/status-badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { chooseDraftValue } from "@/lib/draft-actions";
import { DOC_KEYS, getDraft, getDraftVersion, listDraftTemplates, type DocKey } from "@/lib/drafts-api";
import { fill, formatDateTime } from "@/lib/format";
import { isUuid } from "@/lib/tenders-api";
import { cn } from "@/lib/utils";

export async function generateMetadata() {
  return { title: (await getDictionary()).drafts.title };
}

/**
 * One tender draft (feature D).
 * Left: the open questions, any disagreement between a typed value and an earlier AI reading,
 * and the whole form with a source badge on every value. (No text or speech input on Create
 * tender for now: components/drafts/read-again-form.tsx is kept for it, unused.)
 * Right: Generate, the versions, and for the chosen version (?v=) each document (?doc=) with
 * its preview, the values inserted and the checks, then Approve and the final downloads.
 */
export default async function DraftPage({ params, searchParams }: PageProps<"/[lang]/officer/drafts/[id]">) {
  const { id } = await params;
  if (!isUuid(id)) notFound();
  const [dict, locale, query] = await Promise.all([getDictionary(), getLocale(), searchParams]);
  const d = dict.drafts;
  const [draft, templates] = await Promise.all([getDraft(id), listDraftTemplates()]);
  if (!draft) notFound();
  const template = templates.find((t) => t.key === draft.template_key);
  const labelOf = (name: string) => template?.fields.find((f) => f.name === name)?.label ?? name;
  const base = `/${locale}/officer/drafts/${id}`;

  // Which version and document to show: the URL's, else the current version, else the newest
  const wanted = Number(query.v);
  const summary =
    draft.versions.find((v) => v.number === wanted) ?? draft.versions.find((v) => v.current) ?? draft.versions.at(-1);
  const version = summary ? await getDraftVersion(id, summary.number) : undefined;
  const doc: DocKey = DOC_KEYS.includes(query.doc as DocKey) ? (query.doc as DocKey) : "dtp";
  const current = draft.versions.find((v) => v.current);

  const fields = toFormFields(template, draft);

  return (
    <>
      <PageHeader
        back={{ href: `/${locale}/officer/drafts`, label: d.title }}
        eyebrow={
          <>
            {textOf(draft, "notice_no") && <IdTag>{fill(d.noticeNo, { n: textOf(draft, "notice_no") })}</IdTag>}
            <Pill tone={draftTone[draft.status]} label={d.status[draft.status]} />
          </>
        }
        title={draftName(draft, d.untitled)}
        description={draft.template_title}
        actions={<DraftTabs base={base} active="draft" labels={d.tabs} />}
      />

      <div className="grid items-start gap-6 xl:grid-cols-2">
        {/* ------------------------------------------------ left: the officer's input */}
        <div className="min-w-0 space-y-6">
          {draft.questions.length > 0 && (
            <section aria-labelledby="questions" className="space-y-2 rounded-2xl border border-warning/40 bg-warning-soft/60 p-4">
              <h2 id="questions" className="flex items-center gap-2 font-semibold">
                <HelpCircle className="size-5 text-warning" aria-hidden />
                {d.questionsTitle} ({draft.questions.length})
              </h2>
              <p className="text-sm text-muted-foreground">{d.questionsHint}</p>
              <ul className="space-y-0.5">
                {draft.questions.map((q) => (
                  <li key={`${q.field}-${q.kind}`}>
                    <a href={`#field-${q.field}`} className="group flex items-start gap-2 rounded-lg px-1.5 py-1 text-[15px] hover:bg-card/70">
                      <Pill tone={q.kind === "invalid" || q.kind === "conflict" ? "danger" : "warning"} label={d.questionKind[q.kind]} />
                      <span className="group-hover:underline">{q.question}</span>
                    </a>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {draft.conflicts.length > 0 && (
            <section aria-labelledby="conflicts" className="space-y-3 rounded-2xl border border-danger/40 bg-danger-soft/60 p-5">
              <h2 id="conflicts" className="flex items-center gap-2 font-semibold text-danger">
                <AlertTriangle className="size-5" aria-hidden />
                {d.conflictsTitle}
              </h2>
              <p className="text-sm">{d.conflictHint}</p>
              <ul className="space-y-4">
                {draft.conflicts.map((c) => {
                  const choose = (value: string) => ({ locale, draft_id: id, revision: String(draft.revision), field: c.field, value });
                  return (
                    <li key={c.field} className="space-y-2 rounded-xl bg-card p-4">
                      <p className="font-medium">{labelOf(c.field)}</p>
                      <dl className="grid gap-2 text-[15px] sm:grid-cols-2">
                        <div>
                          <dt className="text-sm text-muted-foreground">{d.conflictYours}</dt>
                          <dd className="font-semibold">{c.yours}</dd>
                        </div>
                        <div>
                          <dt className="text-sm text-muted-foreground">{d.conflictText}</dt>
                          <dd className="font-semibold">{c.text_says}</dd>
                          {c.quote && <dd className="text-sm text-muted-foreground italic">“{c.quote}”</dd>}
                        </div>
                      </dl>
                      <div className="flex flex-wrap gap-2">
                        <ActionButton action={chooseDraftValue} fields={choose(c.yours)} label={d.keepMine} size="default" variant="outline" errors={dict.actionErrors} />
                        <ActionButton action={chooseDraftValue} fields={choose(c.text_says)} label={d.useText} size="default" errors={dict.actionErrors} />
                      </div>
                    </li>
                  );
                })}
              </ul>
            </section>
          )}

          <Card>
            <CardHeader>
              <CardTitle className="font-display text-2xl font-extrabold tracking-tight">{d.formTitle}</CardTitle>
              <p className="text-[15px] text-muted-foreground">{d.formHint}</p>
            </CardHeader>
            <CardContent>
              <DraftFieldsForm
                key={draft.revision}
                locale={locale}
                draftId={id}
                revision={draft.revision}
                fields={fields}
                labels={d}
                errors={dict.actionErrors}
              />
            </CardContent>
          </Card>
        </div>

        {/* ------------------------------------------------ right: documents */}
        <div className="min-w-0 space-y-6">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 font-display text-2xl font-extrabold tracking-tight">
                <FileStack className="size-5 text-brand-accent" aria-hidden />
                {d.docsTitle}
              </CardTitle>
              <p className="text-[15px] text-muted-foreground">{d.docsHint}</p>
            </CardHeader>
            <CardContent className="space-y-6">
              <DocumentStack {...stackFor(draft, template, { ...d.stack, status: d.status })} size="sm" />
              <div className="space-y-2">
                <GenerateForm
                  locale={locale}
                  draftId={id}
                  label={draft.versions.length ? d.regenerate : d.generate}
                  goToField={d.goToField}
                  disabled={!draft.ready_to_generate}
                  variant={current ? "outline" : "default"}
                  errors={dict.actionErrors}
                />
                {!draft.ready_to_generate && <p className="text-sm text-warning">{d.notReady}</p>}
                {draft.ready_to_generate && current && (
                  <p className="text-sm text-muted-foreground">{fill(d.upToDate, { n: current.number })}</p>
                )}
              </div>

              {/* The first Generate puts this tender in the Tenders section */}
              {draft.tender ? (
                <p className="flex flex-wrap items-center gap-2 rounded-xl bg-success-soft p-3 text-[15px] text-success">
                  <Landmark className="size-5 shrink-0" aria-hidden />
                  <span>{fill(d.inTenders, { ref: draft.tender.reference_no })}</span>
                  <Link className="font-semibold underline" href={`/${locale}/officer/tenders/${draft.tender.id}`}>
                    {d.openTender}
                  </Link>
                </p>
              ) : (
                draft.tender_problem && (
                  <p className="flex items-start gap-2 rounded-xl bg-warning-soft p-3 text-[15px] text-warning">
                    <AlertTriangle className="mt-0.5 size-5 shrink-0" aria-hidden />
                    <span>
                      {d.notInTenders} {draft.tender_problem}
                    </span>
                  </p>
                )
              )}

              {draft.versions.length === 0 ? (
                <p className="rounded-xl border border-dashed p-6 text-center text-muted-foreground">{d.noVersion}</p>
              ) : (
                <>
                  <nav aria-label={d.versions} className="space-y-2">
                    <h3 className="font-semibold">{d.versions}</h3>
                    <ul className="flex flex-wrap gap-2">
                      {[...draft.versions].reverse().map((v) => (
                        <li key={v.number}>
                          <Link
                            href={`${base}?v=${v.number}&doc=${doc}`}
                            scroll={false}
                            aria-current={v.number === summary?.number ? "true" : undefined}
                            className={cn(
                              "flex flex-col rounded-xl border px-3 py-2 text-sm transition-colors hover:border-primary/40",
                              v.number === summary?.number && "border-primary bg-primary/5",
                            )}
                          >
                            <span className="flex items-center gap-1.5 font-semibold">
                              {fill(d.version, { n: v.number })}
                              {v.approved_at ? (
                                <Pill tone="success" label={d.status.approved} />
                              ) : v.current ? (
                                <Pill tone="info" label={d.current} />
                              ) : (
                                <Pill tone="neutral" label={d.outdated} />
                              )}
                            </span>
                            <span className="text-muted-foreground">{formatDateTime(v.created_at, locale)}</span>
                            <span className={v.checks_ok ? "text-success" : "text-danger"}>{v.checks_ok ? d.checksOk : d.checksFailed}</span>
                          </Link>
                        </li>
                      ))}
                    </ul>
                  </nav>
                  {version && (
                    <VersionPanel
                      locale={locale}
                      draftId={id}
                      version={version}
                      doc={doc}
                      base={base}
                      labels={{ ...d, version: d.version }}
                      errors={dict.actionErrors}
                    />
                  )}
                </>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  );
}
