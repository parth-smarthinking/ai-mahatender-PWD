import Link from "next/link";

import { ChooseValue } from "@/components/drafts/choose-value";
import { DocumentStack } from "@/components/drafts/document-stack";
import { DraftFieldsForm } from "@/components/drafts/draft-fields-form";
import { DraftHeader } from "@/components/drafts/draft-header";
import { stackFor, stepOf, toFormFields, when } from "@/components/drafts/draft-meta";
import { GenerateForm } from "@/components/drafts/generate-form";
import { DraftIcon } from "@/components/drafts/icons";
import { isMoneyStep, loadDraft } from "@/components/drafts/load-draft";
import { VersionPanel } from "@/components/drafts/version-panel";
import { rich } from "@/components/paper";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { DOC_KEYS, getDraftVersion, type DocKey, type Draft } from "@/lib/drafts-api";
import { fill } from "@/lib/format";

import "@/components/drafts/drafts.css";

export async function generateMetadata() {
  return { title: (await getDictionary()).drafts.title };
}

/**
 * One tender draft (feature D).
 * Left: the open questions, any disagreement between a typed value and an earlier AI reading,
 * and the whole form with a source mark on every value (the items of work, the calculated values
 * and the bidder documents are edited in their own steps). Right: Generate, the versions, and for the chosen version (?v=) each document
 * (?doc=) with its preview, the values inserted and the checks, then Approve; once approved,
 * the final downloads come first.
 */
export default async function DraftPage({ params, searchParams }: PageProps<"/[lang]/officer/drafts/[id]">) {
  const [{ id }, dict, locale, query] = await Promise.all([params, getDictionary(), getLocale(), searchParams]);
  const { draft, template } = await loadDraft(id, locale);
  const d = dict.drafts;
  const base = `/${locale}/officer/drafts/${id}`;
  const fields = template?.fields ?? [];
  const labelOf = (name: string) => fields.find((f) => f.name === name)?.label ?? name;
  // Where each value is edited: on this page, and what is a table in its own step
  const inOwnStep = new Set([
    ...fields.filter((f) => f.type === "items" || f.type === "requirements").map((f) => f.name),
    ...(template?.steps ?? []).filter((st) => isMoneyStep(draft, st)).flatMap((st) => st.fields),
  ]);
  const fieldLinks = Object.fromEntries(
    fields.map((f) => [f.name, `${inOwnStep.has(f.name) ? `${base}/form?step=${stepOf(template, f.name)}` : ""}#field-${f.name}`]),
  );
  const groups = (template?.steps ?? [])
    .map((step, i) => ({ title: `${i + 1} · ${step.title}`, fields: toFormFields(template, draft, step.fields.filter((f) => !inOwnStep.has(f))) }))
    .filter((g) => g.fields.length > 0);

  // Which version and document to show: the URL's, else the current version, else the newest
  const wanted = Number(query.v);
  const current = draft.versions.find((v) => v.current);
  const summary = draft.versions.find((v) => v.number === wanted) ?? current ?? draft.versions.at(-1);
  const version = summary && (await getDraftVersion(id, summary.number));
  const doc: DocKey = DOC_KEYS.includes(query.doc as DocKey) ? (query.doc as DocKey) : "dtp";
  const stack = stackFor(draft, template, { ...d.stack, status: d.status });

  return (
    <div className="dr-page">
      <DraftHeader draft={draft} active="draft" d={d} locale={locale} />

      {draft.questions.length > 0 && (
        <section aria-labelledby="questions" className="pk-note pk-note-warn">
          <DraftIcon name="warning" />
          <div>
            <h2 id="questions" className="font-bold tracking-normal">
              {d.questionsTitle} ({draft.questions.length})
            </h2>
            <p>{d.questionsHint}</p>
            <ul>
              {draft.questions.map((q) => (
                <li key={`${q.field}-${q.kind}`}>
                  <b>{d.questionKind[q.kind]}:</b>{" "}
                  <Link href={fieldLinks[q.field] ?? base} className="underline">
                    {q.question}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        </section>
      )}
      {draft.conflicts.length > 0 && (
        <section aria-labelledby="conflicts" className="pk-note pk-note-red">
          <DraftIcon name="warning" />
          <div className="flex min-w-0 flex-col gap-3">
            <div>
              <h2 id="conflicts" className="font-bold tracking-normal">{d.conflictsTitle}</h2>
              <p>{d.conflictHint}</p>
            </div>
            {draft.conflicts.map((c) => (
              <div key={c.field} className="flex flex-col gap-2">
                <p>
                  <b>{labelOf(c.field)}</b>. {d.conflictYours}: <b>{c.yours}</b>. {d.conflictText}: <b>{c.text_says}</b>
                  {c.quote && <i> “{c.quote}”</i>}
                </p>
                <ChooseValue
                  locale={locale}
                  draftId={id}
                  revision={draft.revision}
                  field={c.field}
                  yours={c.yours}
                  text={c.text_says}
                  labels={{ keepMine: d.keepMine, useText: d.useText }}
                  errors={dict.actionErrors}
                />
              </div>
            ))}
          </div>
        </section>
      )}

      <div className="dr-two">
        <section aria-labelledby="values" className="pk-card">
          <div className="px-[1.375rem] pt-5 pb-1">
            <h2 id="values" className="dr-tileTitle">
              <span className="pk-icon dr-iconSmall pk-icon-navy">
                <DraftIcon name="editPaper" />
              </span>
              {d.formTitle}
            </h2>
            <p>{d.formHint}</p>
          </div>
          <DraftFieldsForm
            key={draft.revision}
            locale={locale}
            draftId={id}
            revision={draft.revision}
            groups={groups}
            labels={d}
            errors={dict.actionErrors}
          />
        </section>

        <section aria-labelledby="documents" className="pk-card">
          <div className="px-[1.375rem] pt-5 pb-1">
            <h2 id="documents" className="dr-tileTitle">
              <span className="pk-icon dr-iconSmall pk-icon-gold">
                <DraftIcon name="papers" />
              </span>
              {d.docsTitle}
            </h2>
            <p>{d.docsHint}</p>
          </div>
          <div className="flex flex-col gap-3.5 px-[1.375rem] pt-1.5 pb-[1.375rem]">
            <DocumentStack small sheets={stack.sheets} state={stack.state} stamp={stack.stamp} summary={stack.summary} />
            <GenerateForm
              locale={locale}
              draftId={id}
              label={draft.versions.length ? d.regenerate : d.generate}
              goToField={d.goToField}
              disabled={!draft.ready_to_generate}
              main={!current}
              fieldLinks={fieldLinks}
              errors={dict.actionErrors}
              className="flex flex-wrap items-center gap-3"
            >
              <span className="text-[0.8125rem] text-muted-foreground">
                {!draft.ready_to_generate ? d.notReady : current ? fill(d.upToDate, { n: current.number }) : null}
              </span>
            </GenerateForm>
            {version?.word?.edited && !version.approved_at && <p className="pk-hint">{fill(d.word.startsAgain, { n: version.number })}</p>}
            <InTenders draft={draft} d={d} href={`/${locale}/officer/tenders`} />
            <div className="dr-eyebrow">{d.versions}</div>
            {draft.versions.length === 0 ? (
              <p className="text-[0.8125rem] text-muted-foreground">{d.noVersion}</p>
            ) : (
              <ul className="dr-versions">
                {[...draft.versions].reverse().map((v) => (
                  <li key={v.number}>
                    <Link href={`${base}?v=${v.number}&doc=${doc}`} scroll={false} aria-current={v.number === summary?.number ? "true" : undefined} className="dr-versionCard">
                      <span className="flex items-center justify-between gap-2">
                        <b className="text-[0.875rem]">{fill(d.version, { n: v.number })}</b>
                        {v.approved_at ? (
                          <span className="pk-chip pk-green">{d.status.approved}</span>
                        ) : v.current ? (
                          <span className="pk-chip pk-navy">{d.current}</span>
                        ) : (
                          <span className="pk-chip pk-grey">{d.outdated}</span>
                        )}
                      </span>
                      <span className="text-muted-foreground">{when(v.created_at)}</span>
                      <span className={v.checks_ok ? "font-semibold text-[#1e7b45]" : "font-semibold text-danger"}>{v.checks_ok ? d.checksOk : d.checksFailed}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
            {version && <VersionPanel locale={locale} draftId={id} version={version} doc={doc} base={base} word={!!draft.setup} dict={dict} />}
          </div>
        </section>
      </div>
    </div>
  );
}

/** The first Generate puts the tender in the Tenders section; or why it is not there yet. */
function InTenders({ draft, d, href }: { draft: Draft; d: Awaited<ReturnType<typeof getDictionary>>["drafts"]; href: string }) {
  if (draft.tender) {
    return (
      <div className="pk-note pk-note-ok">
        <DraftIcon name="office" />
        <span className="flex-1">{rich(d.inTenders, { ref: <b className="font-mono">{draft.tender.reference_no}</b> })}</span>
        <Link href={`${href}/${draft.tender.id}`} className="font-bold underline">
          {d.openTender}
        </Link>
      </div>
    );
  }
  if (!draft.tender_problem) return null;
  return (
    <div className="pk-note pk-note-warn">
      <DraftIcon name="warning" />
      <span>
        {d.notInTenders} {draft.tender_problem}
      </span>
    </div>
  );
}
