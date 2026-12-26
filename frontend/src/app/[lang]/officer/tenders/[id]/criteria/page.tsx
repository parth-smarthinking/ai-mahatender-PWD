import Link from "next/link";
import { notFound } from "next/navigation";
import { Fragment } from "react";

import { ActionButton } from "@/components/action-button";
import { AddCriterionForm, EditCriterionForm } from "@/components/criteria/criterion-forms";
import { RegisterSection, Tag } from "@/components/register";
import { TenderHeader } from "@/components/tender-header";
import { OpenSuggestions, PapersReading } from "@/components/tenders/papers-reading";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getCurrentUser } from "@/lib/auth";
import { checkTitle } from "@/lib/check-title";
import { getTender } from "@/lib/data";
import { applyTemplate, confirmChecklist, deleteCriterion, prepareChecklist } from "@/lib/evaluation-actions";
import {
  CRITERIA_EDITABLE,
  getChecklist,
  getRequirements,
  listChecklistVersions,
  listCriteria,
  PARAM_KINDS,
  TECHNICAL_DOC_TYPES,
  type Criterion,
} from "@/lib/evaluation-api";
import { fill, formatDay, formatTime } from "@/lib/format";
import { limitText } from "@/lib/limit-text";
import { pageLink } from "@/lib/page-link";
import { listDocuments } from "@/lib/tenders-api";
import { cn } from "@/lib/utils";

export async function generateMetadata() {
  return { title: (await getDictionary()).checklist.title };
}

/**
 * The eligibility checklist. The confirmed version is read-only, because bidders are verified
 * against it. "Prepare version n" (?edit=1) opens the working copy: each line can be corrected
 * (?item=), and confirming it makes the next version.
 */
export default async function CriteriaPage({ params, searchParams }: PageProps<"/[lang]/officer/tenders/[id]/criteria">) {
  const { id } = await params;
  const [dict, locale, tender, user, query] = await Promise.all([getDictionary(), getLocale(), getTender(id), getCurrentUser(), searchParams]);
  if (!tender) notFound();
  const [criteria, documents, checklist, versions, reading] = await Promise.all([
    listCriteria(id),
    listDocuments(id),
    getChecklist(id),
    listChecklistVersions(id),
    getRequirements(id).catch(() => null), // it opens the papers in the file storage
  ]);

  const c = dict.checklist;
  const here = `/${locale}/officer/tenders/${id}/criteria`;
  const isOfficer = user?.role === "admin" || user?.role === "tender_officer";
  const locked = !CRITERIA_EDITABLE.includes(tender.status);
  const canEdit = isOfficer && !locked;
  const editing = canEdit && criteria.length > 0 && (!checklist || query.edit === "1");
  const item = editing && typeof query.item === "string" ? query.item : null;
  const next = (checklist?.version ?? 0) + 1;
  const fields = { locale, tender_id: id };
  const when = (iso: string) => `${formatDay(iso)} ${formatTime(iso)}`;
  const current = versions.find((version) => version.in_force);
  const papers = documents.filter((doc) => !doc.bid_id && ["nit", "dtp", "corrigendum"].includes(doc.doc_type ?? ""));
  const paperName = (documentId: string) => {
    const type = documents.find((doc) => doc.id === documentId)?.doc_type;
    return type && type in c.paper ? c.paper[type as keyof typeof c.paper] : c.paper.nit;
  };
  const docLabel = (type: string) => (type in dict.docTypes ? dict.docTypes[type as keyof typeof dict.docTypes] : type);
  const toSubmit = [...new Set(criteria.flatMap((cr) => cr.evidence_doc_types))];
  const sourceFields = { labels: dict.verification, sources: papers.map((doc) => ({ id: doc.id, name: doc.original_filename })) };

  const source = (cr: Criterion) => {
    const quote = cr.nit_evidence?.quote ?? null;
    const place = cr.clause ?? (cr.nit_evidence?.page ? { document_id: cr.nit_evidence.document_id, page: cr.nit_evidence.page } : null);
    if (!place) return cr.source === "template" ? c.template : cr.source === "nit_ai" ? c.ai : c.officer;
    return (
      <>
        <a href={pageLink(locale, id, place, [quote])} target="_blank" rel="noopener" className="rg-link">
          {fill(c.page, { name: paperName(place.document_id), n: place.page })}
        </a>{" "}
        {quote && <span className="text-muted-foreground">“{quote.length > 90 ? `${quote.slice(0, 90)}…` : quote}”</span>}
      </>
    );
  };

  return (
    <>
      <TenderHeader tender={tender} locale={locale} active="criteria" />
      <div className="mt-5 flex flex-col gap-4">
        {/* Which version this is, and what can be done with it */}
        <div className="flex flex-wrap items-center gap-3.5 rounded-[0.375rem] border border-l-4 border-l-foreground bg-card px-4 py-3">
          {(checklist || editing) && (
            <Tag colour={editing ? "amber" : "ink"} className="px-2 py-[0.1875rem]">
              {editing ? fill(c.draft, { n: next }) : fill(c.confirmed, { n: checklist?.version ?? 1 })}
            </Tag>
          )}
          <span className="min-w-[16.25rem] flex-1 text-[0.8125rem]">
            {editing ? c.draftText : !checklist ? (isOfficer ? c.none : c.noneRead) : (
              <>
                {current && fill(current.confirmed_by ? c.frozen : c.frozenNoName, { name: current.confirmed_by ?? "", when: when(current.confirmed_at), files: current.sources.join(", ") })}{" "}
                <span className={checklist.sources_current ? "font-semibold text-success" : "font-semibold text-warning"}>{checklist.sources_current ? c.unchanged : c.changed}</span>
              </>
            )}
          </span>
          {versions.length > 0 && (
            <Link href={query.history === "1" ? here : `${here}?history=1`} aria-expanded={query.history === "1"} className="rg-btn2 rg-small">
              {c.history}
            </Link>
          )}
          {canEdit && checklist && (
            <Link href={editing ? here : `${here}?edit=1`} className={editing ? "rg-btn2 rg-small" : "rg-btn3 rg-small"}>
              {editing ? fill(c.cancel, { n: checklist.version }) : fill(c.prepare, { n: next })}
            </Link>
          )}
          {canEdit && criteria.length === 0 && <ActionButton action={prepareChecklist} fields={fields} label={c.start} errors={dict.actionErrors} look="rg-btn3 rg-small" />}
        </div>

        {query.history === "1" && (
          <RegisterSection id="checklist-versions" title={c.versionsTitle}>
            <ul>
              {versions.map((version) => (
                <li key={version.version} className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-[#e4e2dd] px-4 py-2.5 text-[0.8125rem] last:border-b-0">
                  <b>{fill(c.versionLine, { n: version.version })}</b>
                  <span>{fill(version.confirmed_by ? c.by2 : c.by2NoName, { name: version.confirmed_by ?? "", when: when(version.confirmed_at) })}</span>
                  <span className="text-muted-foreground">{version.sources.join(", ")}</span>
                  {version.in_force && <Tag colour="green">{c.inForce}</Tag>}
                </li>
              ))}
            </ul>
          </RegisterSection>
        )}

        <div className="flex flex-wrap items-start gap-5">
          <div className="flex min-w-0 flex-[2_1_38.75rem] flex-col gap-4">
            <RegisterSection
              id="checklist"
              title={c.title}
              end={
                <span className="flex items-center gap-3 text-[0.75rem] text-muted-foreground">
                  {editing ? (
                    <>
                      <ActionButton action={applyTemplate} fields={{ ...fields, replace: "true" }} label={c.useTemplate} confirm={dict.criteria.replaceConfirm} danger
                        errors={dict.actionErrors} look="rg-link cursor-pointer" />
                      <Link href={item === "new" ? `${here}?edit=1` : `${here}?edit=1&item=new#new`} className="rg-link">
                        {item === "new" ? c.close : c.add}
                      </Link>
                    </>
                  ) : locked ? c.locked : !isOfficer ? c.viewer : checklist ? c.readOnly : null}
                </span>
              }
            >
              <div className="overflow-x-auto">
                <table className="rg-table min-w-[47.5rem] [&_td]:align-top [&_td]:leading-[1.45]">
                  <thead>
                    <tr>
                      <th scope="col" className="w-[6%]">{c.columns.code}</th>
                      <th scope="col" className="w-[30%]">{c.columns.criterion}</th>
                      <th scope="col" className="w-[26%]">{c.columns.limit}</th>
                      <th scope="col" className="w-[12%]">{c.columns.by}</th>
                      <th scope="col" className="w-[26%]">{c.columns.source}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {criteria.length === 0 && (
                      <tr>
                        <td colSpan={5}>{dict.matrix.noCriteria}</td>
                      </tr>
                    )}
                    {criteria.map((cr) => {
                      const limit = limitText(cr, c.limits, locale);
                      const warn = cr.needs_verification || cr.warnings.length > 0;
                      return (
                        <Fragment key={cr.id}>
                          <tr id={cr.code} className={warn ? "scroll-mt-6 bg-[#fffbf2]" : "scroll-mt-6"}>
                            <td className="font-bold whitespace-nowrap">{cr.code}</td>
                            <td>
                              <b>{checkTitle(cr, dict.flow.checkNames, locale)}</b>{" "}
                              {cr.needs_verification && <Tag colour="amber" className="rounded-[2px] px-[0.3125rem] py-px text-[0.625rem]">{c.verify}</Tag>}
                              {!cr.mandatory && <Tag colour="grey" className="rounded-[2px] px-[0.3125rem] py-px text-[0.625rem]">{c.optional}</Tag>}
                              {cr.rule_text && <span className="line-clamp-3 text-muted-foreground">{cr.rule_text}</span>}
                              {editing && (
                                <Link href={item === cr.id ? `${here}?edit=1#${cr.code}` : `${here}?edit=1&item=${cr.id}#${cr.code}`} className="rg-link text-[0.75rem]">
                                  {item === cr.id ? c.close : c.edit}
                                </Link>
                              )}
                            </td>
                            <td className={cn("[overflow-wrap:anywhere]", /[₹×]/.test(limit) && "font-mono")}>{limit}</td>
                            <td>{c.by[cr.method]}</td>
                            <td className="[overflow-wrap:anywhere]">
                              {source(cr)}
                              {cr.warnings.map((warning) => (
                                <span key={warning} className="block text-warning">
                                  {warning}
                                </span>
                              ))}
                            </td>
                          </tr>
                          {item === cr.id && (
                            <tr>
                              <td colSpan={5} className="bg-background">
                                <EditCriterionForm locale={locale} tenderId={id} criterion={cr} paramKinds={PARAM_KINDS} paramNames={dict.paramNames} labels={dict.criteria}
                                  errors={dict.actionErrors} sourceFields={sourceFields} />
                                <ActionButton className="mt-3" action={deleteCriterion} fields={{ ...fields, criterion_id: cr.id }} label={`${dict.criteria.delete} ${cr.code}`}
                                  confirm={fill(dict.criteria.deleteConfirm, { code: cr.code })} danger errors={dict.actionErrors} look="rg-link cursor-pointer text-[0.8125rem]" />
                              </td>
                            </tr>
                          )}
                        </Fragment>
                      );
                    })}
                    {item === "new" && (
                      <tr id="new">
                        <td colSpan={5} className="bg-background">
                          <AddCriterionForm locale={locale} tenderId={id} docTypes={TECHNICAL_DOC_TYPES.map((value) => ({ value, label: docLabel(value) }))} labels={dict.criteria}
                            errors={dict.actionErrors} sourceFields={sourceFields} documentCheckLabel={dict.verification.documentCheck} />
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
              {editing && (
                <div className="border-t px-4 py-3.5">
                  <ActionButton action={confirmChecklist} fields={fields} label={c.confirm} errors={dict.actionErrors} look="rg-btn" className="flex flex-wrap items-end gap-3">
                    <label className="rg-field w-60" data-plain>
                      {c.closing}
                      <input suppressHydrationWarning name="closing" type="datetime-local" defaultValue={tender.bidEndInput ?? ""} className="rg-input h-[2.375rem]" />
                    </label>
                  </ActionButton>
                </div>
              )}
            </RegisterSection>
            {reading && (editing || (canEdit && criteria.length === 0)) && <OpenSuggestions reading={reading} fields={fields} canEdit={canEdit} dict={dict} locale={locale} />}
          </div>

          <aside className="flex min-w-0 flex-[1_1_20rem] flex-col gap-4">
            <PapersReading reading={reading} fields={fields} canEdit={canEdit} dict={dict} locale={locale} />
            <section className="rg-section flex flex-col gap-2 px-4 py-3.5">
              <h2 className="rg-h2">{dict.reading.submit}</h2>
              {toSubmit.length === 0 ? (
                <p className="text-[0.8125rem] text-muted-foreground">{dict.reading.submitNone}</p>
              ) : (
                <ul className="list-disc pl-[1.125rem] text-[0.8125rem] leading-[1.8]">
                  {toSubmit.map((type) => (
                    <li key={type}>{docLabel(type)}</li>
                  ))}
                </ul>
              )}
            </section>
          </aside>
        </div>
      </div>
    </>
  );
}
