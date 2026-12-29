import Link from "next/link";

import { DraftHeader } from "@/components/drafts/draft-header";
import { savedText, stackFor, stepOf, textOf, toFormFields, when } from "@/components/drafts/draft-meta";
import type { FormField } from "@/components/drafts/draft-field";
import { GenerateForm } from "@/components/drafts/generate-form";
import { DraftIcon } from "@/components/drafts/icons";
import { isMoneyStep, loadDraft } from "@/components/drafts/load-draft";
import { moneyRows } from "@/components/drafts/money-rows";
import { MoneyStep } from "@/components/drafts/money-step";
import { ProgressPanel } from "@/components/drafts/progress-panel";
import { SetupBar } from "@/components/drafts/setup-bar";
import { subWorkNames, type SetupNames } from "@/components/drafts/setup-names";
import { ClausesReview, MoneyReview, RequirementsReview, SetupReview, SubWorksReview } from "@/components/drafts/setup-review";
import { SourceBadge } from "@/components/drafts/source-badge";
import { StepForm } from "@/components/drafts/step-form";
import { Stepper, type StepItem } from "@/components/drafts/stepper";
import { getDictionary, getLocale, type Dictionary } from "@/i18n/dictionaries";
import { CALCULATED_NAMES, type Draft, type DraftTemplate } from "@/lib/drafts-api";
import { allItems, formatPaise, itemAmount, itemsTotal, type ItemRow } from "@/lib/draft-items";
import { fill, formatINR } from "@/lib/format";

import "@/components/drafts/drafts.css";

export async function generateMetadata() {
  return { title: (await getDictionary()).drafts.title };
}

/**
 * The form in steps (feature D): the template's fields a few at a time, in the order the
 * template sets (identity, work, money, dates, standard entries), then a review of every value
 * and "Generate documents". ?step=1..N is a step, N+1 the review; &check=1 shows the step's
 * "Missing" errors (after the officer pressed Next with empty boxes). A draft with a setup has
 * the steps of its kinds of work instead, with its setup above them.
 */
export default async function DraftStepsPage({ params, searchParams }: PageProps<"/[lang]/officer/drafts/[id]/form">) {
  const [{ id }, dict, locale, query] = await Promise.all([params, getDictionary(), getLocale(), searchParams]);
  const { draft, template, options, names } = await loadDraft(id, locale);
  const d = dict.drafts;
  const s = d.steps;
  const steps = template?.steps ?? [];
  const base = `/${locale}/officer/drafts/${id}`;
  const stepHref = (n: number, check = false) => `${base}/form?step=${n}${check ? "&check=1" : ""}`;

  const total = steps.length + 1; // the review is the last step
  const asked = Number(query.step);
  const current = Number.isInteger(asked) && asked >= 1 && asked <= total ? asked : 1;
  const check = query.check === "1";

  // A step is done when none of its fields has an error; it "has a problem" when an error sits
  // on a value the officer already gave (a "Missing" on an empty box is not a problem yet).
  const noCost = !textOf(draft, "estimated_cost") && !draft.calculated?.emd?.value; // nothing to calculate from yet
  const done = steps.map((st) => st.fields.every((f) => !draft.errors[f]) && !(noCost && isMoneyStep(draft, st)));
  const given = (f: string) => { const v = draft.fields[f]?.value; return v && typeof v === "object" ? allItems(v).length > 0 : !!v; };
  const items: StepItem[] = [
    ...steps.map((st, i) => ({
      title: st.title,
      done: done[i],
      problem: st.fields.some((f) => draft.errors[f] && given(f)),
      reachable: i + 1 <= current || done.slice(0, i).every(Boolean),
    })),
    { title: s.review, done: false, problem: false, reachable: done.every(Boolean) },
  ];
  const step = steps[current - 1];
  const money = isMoneyStep(draft, step);
  const calculated: readonly string[] = CALCULATED_NAMES;

  return (
    <div className="dr-page">
      <DraftHeader draft={draft} active="form" note={savedText(draft.updated_at, new Date().getTime(), d)} d={d} locale={locale} />
      {draft.setup && names && (
        <SetupBar
          locale={locale}
          draftId={id}
          revision={draft.revision}
          setup={draft.setup}
          names={names}
          options={draft.versions.length === 0 ? options : undefined}
          fieldLabels={Object.fromEntries((template?.fields ?? []).map((f) => [f.name, f.label]))}
          labels={{ ...d.setup, cancel: dict.common.cancel }}
          errors={dict.actionErrors}
        />
      )}
      <Stepper steps={items} current={current} href={(n) => stepHref(n)} labels={s} />
      <div className="dr-form">
        <section aria-labelledby="step" className="pk-card dr-sheet">
          <div>
            <span className="dr-stepNo">{fill(s.stepOf, { n: current, total })}</span>
          </div>
          <h2 id="step">{step ? step.title : s.reviewTitle}</h2>
          <p>{step ? step.help : s.reviewHint}</p>
          {step ? (
            <>
              {check && !done[current - 1] && (
                <p role="alert" className="pk-note pk-note-red mt-3">
                  <DraftIcon name="warning" /> {s.fixFirst}
                </p>
              )}
              <StepForm
                key={draft.revision}
                locale={locale}
                draftId={id}
                revision={draft.revision}
                step={current}
                last={current === steps.length}
                fields={toFormFields(
                  template,
                  draft,
                  money ? step.fields.filter((f) => !calculated.includes(f)) : step.fields,
                  (_name, value) => check || value !== "",
                  names && subWorkNames(draft),
                )}
                labels={{ ...d, ...s, docTypes: dict.docTypes, paramNames: dict.paramNames }}
                errors={dict.actionErrors}
              >
                {money && (
                  <MoneyStep
                    rows={moneyRows(draft, d.money.names, check)}
                    costHref={noCost ? `${stepHref(stepOf(template, "items"))}#field-items` : null}
                    labels={d.money}
                  />
                )}
              </StepForm>
            </>
          ) : (
            <Review draft={draft} template={template} base={base} stepHref={stepHref} names={names} dict={dict} locale={locale} />
          )}
        </section>
        <ProgressPanel stack={stackFor(draft, template, { ...d.stack, status: d.status })} d={d} />
      </div>
    </div>
  );
}

/** The last step: every value once more, what still has to be done, and "Generate documents". */
function Review({
  draft,
  template,
  base,
  stepHref,
  names,
  dict,
  locale,
}: {
  draft: Draft;
  template: DraftTemplate | undefined;
  base: string;
  stepHref: (n: number, check?: boolean) => string;
  names: SetupNames | undefined; // of a draft with a setup
  dict: Dictionary;
  locale: "en" | "mr";
}) {
  const d = dict.drafts;
  const s = d.steps;
  const steps = template?.steps ?? [];
  const fieldLinks = Object.fromEntries((template?.fields ?? []).map((f) => [f.name, `${stepHref(stepOf(template, f.name), true)}#field-${f.name}`]));
  const labelOf = (name: string) => template?.fields.find((f) => f.name === name)?.label ?? name;
  const problems = Object.entries(draft.errors);
  const made = draft.versions.find((v) => v.current);

  return (
    <>
      {names && <SetupReview names={names} d={d} />}
      {steps.map((st, i) => (
        <section key={st.key} aria-labelledby={`review-${st.key}`}>
          <h3 id={`review-${st.key}`} className="dr-group">
            <span>
              {i + 1} · {st.title}
            </span>
            <Link href={stepHref(i + 1)} aria-label={`${s.edit}: ${st.title}`} className="tracking-normal text-primary normal-case underline">
              {s.edit}
            </Link>
          </h3>
          {isMoneyStep(draft, st) ? <MoneyReview draft={draft} d={d} /> : <dl>
            {toFormFields(template, draft, st.fields, undefined, names && subWorkNames(draft)).map((f) => (
              <div key={f.name} className="dr-row">
                <dt className="dr-rowName">{f.label}</dt>
                <dd className="dr-value">
                  {f.requirements ? (
                    <RequirementsReview rows={f.requirements} dict={dict} />
                  ) : f.subWorks ? (
                    <SubWorksReview draft={draft} works={f.subWorks} d={d} />
                  ) : f.rows?.length ? (
                    <ItemsSummary rows={f.rows} labels={{ ...s, item: d.items.item }} />
                  ) : (
                    <span className="min-w-0 font-semibold break-words">{shown(f) ?? s.empty}</span>
                  )}
                  {f.source && (f.value || !!f.rows?.length) && (
                    <SourceBadge small source={f.source} label={d.source[f.source]} hint={fill(d.sourceHint[f.source], { quote: f.quote ?? "" })} />
                  )}
                </dd>
                {(f.error || f.warnings.length > 0) && (
                  <dd className="pk-hint flex flex-col gap-1">
                    {f.error && (
                      <span className="dr-hintBad">
                        <DraftIcon name="warning" size={0.875} /> {f.error}
                      </span>
                    )}
                    {f.warnings.map((w) => (
                      <span key={w} className="dr-hintWarn">
                        <DraftIcon name="warning" size={0.875} /> {w}
                      </span>
                    ))}
                  </dd>
                )}
              </div>
            ))}
          </dl>}
        </section>
      ))}
      {names && <ClausesReview draft={draft} names={names} d={d} />}

      <div className="mt-4 flex flex-col gap-3.5">
        {problems.length > 0 && (
          <div className="pk-note pk-note-red">
            <DraftIcon name="warning" />
            <div>
              {fill(s.problems, { n: problems.length })}
              <ul>
                {problems.map(([name, message]) => (
                  <li key={name}>
                    <Link href={fieldLinks[name] ?? stepHref(1)} className="font-bold underline">
                      {labelOf(name)}
                    </Link>
                    {": "}
                    {message} · {fill(s.inStep, { n: stepOf(template, name) })}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}
        {draft.conflicts.length > 0 && (
          <p className="pk-note pk-note-warn">
            <DraftIcon name="warning" />
            <span>
              {s.conflicts}{" "}
              <Link href={base} className="font-bold underline">
                {d.tabs.draft}
              </Link>
            </span>
          </p>
        )}
        {draft.ready_to_generate && draft.warnings.length > 0 && <p className="pk-hint">{s.warningsNote}</p>}
        <GenerateForm
          main
          locale={locale}
          draftId={draft.id}
          label={draft.versions.length ? d.regenerate : d.generate}
          goToField={d.goToField}
          disabled={!draft.ready_to_generate}
          fieldLinks={fieldLinks}
          errors={dict.actionErrors}
          className="dr-foot"
          back={
            <Link href={stepHref(steps.length)} className="pk-btn2">
              ← {s.back}
            </Link>
          }
        />
        {made && (
          <p className="pk-hint">
            {fill(d.upToDate, { n: made.number })}{" "}
            <Link href={`${base}?v=${made.number}`} className="font-semibold text-primary underline">
              {s.seeDocuments}
            </Link>
          </p>
        )}
      </div>
    </>
  );
}

function shown(f: FormField): string | null {
  if (!f.value) return null;
  if (f.type === "amount" && /^\d+$/.test(f.value)) return formatINR(Number(f.value));
  return f.type === "datetime" ? when(f.value) : f.value;
}

/** Schedule B on the review: each item with quantity × rate = amount, then the total. */
function ItemsSummary({ rows, labels }: { rows: ItemRow[]; labels: { item: string; itemsCount: string; itemsTotal: string } }) {
  return (
    <div className="flex min-w-0 flex-1 flex-col gap-2">
      <b>{fill(labels.itemsCount, { n: rows.length })}</b>
      <ol className="flex flex-col gap-2 text-[0.8125rem]">
        {rows.map((r, i) => {
          const amount = itemAmount(r);
          return (
            <li key={i}>
              <p className="line-clamp-2 break-words">
                {fill(labels.item, { n: i + 1 })}. {r.description}
              </p>
              <p className="font-mono text-[0.75rem] text-muted-foreground">
                {r.quantity} {r.unit} × {r.rate ? formatPaise(Number(r.rate)) : "–"} = {amount === null ? "–" : formatPaise(amount)}
              </p>
            </li>
          );
        })}
      </ol>
      <p className="flex justify-between gap-2 font-semibold">
        {labels.itemsTotal} <span className="font-mono">{formatPaise(itemsTotal(rows).total)}</span>
      </p>
    </div>
  );
}
