import { AlertTriangle, CheckCircle2, ClipboardCheck, FileStack, PencilLine } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { DocumentStack } from "@/components/drafts/document-stack";
import { draftName, draftTone, stackFor, stepOf, toFormFields, textOf } from "@/components/drafts/draft-meta";
import { DraftTabs } from "@/components/drafts/draft-tabs";
import { GenerateForm } from "@/components/drafts/generate-form";
import { SourceBadge } from "@/components/drafts/source-badge";
import { StepForm } from "@/components/drafts/step-form";
import { Stepper, type StepItem } from "@/components/drafts/stepper";
import { IdTag, PageHeader } from "@/components/page-header";
import { Pill } from "@/components/status-badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getDraft, listDraftTemplates, type FieldType } from "@/lib/drafts-api";
import { fill, formatDateTime, formatINR } from "@/lib/format";
import { formatPaise, itemAmount, itemsTotal, type ItemRow } from "@/lib/draft-items";
import { isUuid } from "@/lib/tenders-api";

export async function generateMetadata() {
  return { title: (await getDictionary()).drafts.title };
}

/**
 * The form in steps (feature D): the template's fields a few at a time, in the order the
 * template sets (identity, work, money, dates, standard entries), then a review of every value
 * and "Generate documents". ?step=1..N is a step, N+1 the review; &check=1 shows the step's
 * "Missing" errors (after the officer pressed Next with empty boxes).
 */
export default async function DraftStepsPage({ params, searchParams }: PageProps<"/[lang]/officer/drafts/[id]/form">) {
  const { id } = await params;
  if (!isUuid(id)) notFound();
  const [dict, locale, query] = await Promise.all([getDictionary(), getLocale(), searchParams]);
  const d = dict.drafts;
  const s = d.steps;
  const [draft, templates] = await Promise.all([getDraft(id), listDraftTemplates()]);
  if (!draft) notFound();
  const template = templates.find((t) => t.key === draft.template_key);
  const steps = template?.steps ?? [];
  const base = `/${locale}/officer/drafts/${id}`;
  const stepHref = (n: number, check = false) => `${base}/form?step=${n}${check ? "&check=1" : ""}`;

  const review = steps.length + 1;
  const asked = Number(query.step);
  const current = Number.isInteger(asked) && asked >= 1 && asked <= review ? asked : 1;
  const check = query.check === "1";

  // A step is done when none of its fields has an error; it "has a problem" when an error sits
  // on a value the officer already gave (a "Missing" on an empty box is not a problem yet).
  const done = steps.map((st) => st.fields.every((f) => !draft.errors[f]));
  const given = (f: string) => { const v = draft.fields[f]?.value; return Array.isArray(v) ? v.length > 0 : !!v; };
  const problem = steps.map((st) => st.fields.some((f) => draft.errors[f] && given(f)));
  const items: StepItem[] = [
    ...steps.map((st, i) => ({
      title: st.title,
      done: done[i],
      problem: problem[i],
      reachable: i + 1 <= current || done.slice(0, i).every(Boolean),
    })),
    { title: s.review, done: false, problem: false, reachable: done.every(Boolean) },
  ];

  const stack = stackFor(draft, template, { ...d.stack, status: d.status });

  const header = (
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
        actions={<DraftTabs base={base} active="form" labels={d.tabs} />}
      />
      <Stepper steps={items} current={current} href={(n) => stepHref(n)} labels={s} />
    </>
  );

  // ------------------------------------------------------------------ one step
  if (current < review) {
    const st = steps[current - 1];
    const fields = toFormFields(template, draft, st.fields, (_name, value) => check || value !== "");
    return (
      <>
        {header}
        <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_380px]">
          <Card>
            <CardHeader>
              <p className="text-[12px] tracking-[0.12em] text-brand-accent uppercase font-bold">{fill(s.stepOf, { n: current, total: steps.length })}</p>
              <CardTitle className="font-display text-2xl font-extrabold tracking-tight">{st.title}</CardTitle>
              {st.help && <p className="text-[15px] text-muted-foreground">{st.help}</p>}
            </CardHeader>
            <CardContent>
              {check && !done[current - 1] && (
                <p role="alert" className="mb-5 flex items-start gap-2 rounded-xl bg-danger-soft p-3 text-sm text-danger">
                  <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
                  {s.fixFirst}
                </p>
              )}
              <StepForm
                key={draft.revision}
                locale={locale}
                draftId={id}
                revision={draft.revision}
                step={current}
                last={current === steps.length}
                fields={fields}
                labels={{ ...d, ...s }}
                errors={dict.actionErrors}
              />
            </CardContent>
          </Card>
          <aside className="sticky top-6 hidden space-y-2 xl:block">
            <DocumentStack {...stack} />
            <div className="flex items-end justify-between border-t border-rule pt-3">
              <div>
                <p className="text-[11px] tracking-[0.12em] text-muted-foreground uppercase font-bold">{s.filled}</p>
                <p className="figures font-display text-4xl leading-none font-extrabold tracking-tight">
                  {Math.round(stack.progress * steps.length)}
                  <span className="text-xl text-muted-foreground">/{steps.length}</span>
                </p>
              </div>
              <p className="max-w-[11rem] text-right text-[11px] leading-relaxed text-muted-foreground uppercase font-bold">
                {stack.docs.slice().reverse().join(" · ")}
              </p>
            </div>
          </aside>
        </div>
      </>
    );
  }

  // ------------------------------------------------------------------ review + generate
  const typeOf = (name: string): FieldType => template?.fields.find((f) => f.name === name)?.type ?? "text";
  const show = (name: string, value: string | null) => {
    if (!value) return null;
    if (typeOf(name) === "amount" && /^\d+$/.test(value)) return formatINR(Number(value));
    if (typeOf(name) === "datetime") return formatDateTime(value, locale);
    return value;
  };
  const errorList = Object.entries(draft.errors);
  const fieldLinks = Object.fromEntries(
    (template?.fields ?? []).map((f) => [f.name, `${stepHref(stepOf(template, f.name), true)}#field-${f.name}`]),
  );
  const current_version = draft.versions.find((v) => v.current);

  return (
    <>
      {header}
      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 font-display text-2xl font-extrabold tracking-tight">
              <ClipboardCheck className="size-5 text-brand-accent" aria-hidden />
              {s.reviewTitle}
            </CardTitle>
            <p className="text-[15px] text-muted-foreground">{s.reviewHint}</p>
          </CardHeader>
          <CardContent className="space-y-6">
            {steps.map((st, i) => (
              <section key={st.key} aria-labelledby={`review-${st.key}`} className="space-y-2">
                <div className="flex items-center justify-between gap-3 border-b pb-2">
                  <h2 id={`review-${st.key}`} className="font-semibold">
                    {i + 1}. {st.title}
                  </h2>
                  <Link href={stepHref(i + 1)} className={buttonVariants({ variant: "ghost", size: "sm" })}>
                    <PencilLine className="size-4" aria-hidden />
                    {s.edit}
                    <span className="sr-only"> {st.title}</span>
                  </Link>
                </div>
                <dl className="divide-y">
                  {toFormFields(template, draft, st.fields).map((f) => (
                    <div key={f.name} className="grid gap-1 py-2.5 sm:grid-cols-[minmax(0,2fr)_minmax(0,3fr)] sm:gap-4">
                      <dt className="text-sm text-muted-foreground">{f.label}</dt>
                      <dd className="min-w-0 space-y-1">
                        <div className="flex flex-wrap items-start gap-2">
                          {f.rows ? (
                            <ItemsSummary rows={f.rows} labels={{ ...s, item: d.items.item }} empty={s.empty} />
                          ) : (
                            <span className="min-w-0 font-medium break-words">
                              {show(f.name, f.value) ?? <span className="text-muted-foreground italic">{s.empty}</span>}
                            </span>
                          )}
                          {f.source && (f.value || f.rows?.length) && (
                            <SourceBadge source={f.source} label={d.source[f.source]} hint={fill(d.sourceHint[f.source], { quote: f.quote ?? "" })} />
                          )}
                        </div>
                        {f.error && (
                          <p className="flex items-start gap-1.5 text-sm font-medium text-danger">
                            <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
                            {f.error}
                          </p>
                        )}
                        {f.warnings.map((w) => (
                          <p key={w} className="flex items-start gap-1.5 text-sm text-warning">
                            <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
                            {w}
                          </p>
                        ))}
                      </dd>
                    </div>
                  ))}
                </dl>
              </section>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 font-display text-2xl font-extrabold tracking-tight">
              <FileStack className="size-5 text-brand-accent" aria-hidden />
              {d.docsTitle}
            </CardTitle>
            <p className="text-[15px] text-muted-foreground">{d.docsHint}</p>
          </CardHeader>
          <CardContent className="space-y-4">
            <DocumentStack {...stack} size="sm" />
            {errorList.length > 0 && (
              <div role="alert" className="space-y-2 rounded-xl bg-danger-soft p-4 text-sm text-danger">
                <p className="font-medium">{fill(s.problems, { n: errorList.length })}</p>
                <ul className="space-y-1">
                  {errorList.map(([name, message]) => (
                    <li key={name}>
                      <Link href={fieldLinks[name] ?? stepHref(1)} className="underline underline-offset-4">
                        {template?.fields.find((f) => f.name === name)?.label ?? name}
                      </Link>
                      {": "}
                      {message} · {fill(s.inStep, { n: stepOf(template, name) })}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {draft.conflicts.length > 0 && (
              <p className="rounded-xl bg-warning-soft p-3 text-sm text-warning">
                {s.conflicts}{" "}
                <Link href={base} className="font-medium underline underline-offset-4">
                  {d.tabs.draft}
                </Link>
              </p>
            )}
            {draft.ready_to_generate && draft.warnings.length > 0 && (
              <p className="text-sm text-muted-foreground">{s.warningsNote}</p>
            )}
            <GenerateForm
              locale={locale}
              draftId={id}
              label={draft.versions.length ? d.regenerate : d.generate}
              goToField={d.goToField}
              disabled={!draft.ready_to_generate}
              fieldLinks={fieldLinks}
              errors={dict.actionErrors}
            />
            {current_version && (
              <p className="flex items-start gap-2 text-sm text-muted-foreground">
                <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-success" aria-hidden />
                <span>
                  {fill(d.upToDate, { n: current_version.number })}{" "}
                  <Link href={`${base}?v=${current_version.number}`} className="font-medium text-primary underline underline-offset-4">
                    {s.seeDocuments}
                  </Link>
                </span>
              </p>
            )}
          </CardContent>
        </Card>
      </div>
    </>
  );
}

/** Schedule B on the review: each item with quantity × rate = amount, then the total. */
function ItemsSummary({ rows, labels, empty }: { rows: ItemRow[]; labels: { item: string; itemsCount: string; itemsTotal: string }; empty: string }) {
  if (rows.length === 0) return <span className="text-muted-foreground italic">{empty}</span>;
  const { total } = itemsTotal(rows);
  return (
    <div className="w-full min-w-0 space-y-2">
      <p className="font-medium">{fill(labels.itemsCount, { n: rows.length })}</p>
      <ol className="space-y-2 text-sm">
        {rows.map((r, i) => {
          const amount = itemAmount(r);
          return (
            <li key={i} className="rounded-lg bg-muted/40 p-2.5">
              <p className="line-clamp-2 break-words">
                <span className="font-semibold">{fill(labels.item, { n: i + 1 })}.</span> {r.description}
              </p>
              <p className="text-muted-foreground tabular-nums">
                {r.quantity} {r.unit} × {r.rate ? formatPaise(Number(r.rate)) : "—"} ={" "}
                <span className="font-semibold text-foreground">{amount === null ? "—" : formatPaise(amount)}</span>
              </p>
            </li>
          );
        })}
      </ol>
      <p className="flex justify-between gap-2 font-semibold tabular-nums">
        <span>{labels.itemsTotal}</span>
        {formatPaise(total)}
      </p>
    </div>
  );
}
