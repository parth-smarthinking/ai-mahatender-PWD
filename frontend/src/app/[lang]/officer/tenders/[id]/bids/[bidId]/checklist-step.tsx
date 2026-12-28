import { BidAction } from "@/components/bid/bid-action";
import { MoreRequirements, type FoundRow } from "@/components/bid/more-requirements";
import { RefreshWhile } from "@/components/bid/refresh-while";
import { rich } from "@/components/paper";
import { ChecklistForm, type ChecklistRow, type PlaceLink } from "@/components/verification/checklist-form";
import type { Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { checkTitle } from "@/lib/check-title";
import { openChecklist, readRequirements } from "@/lib/evaluation-actions";
import { getRequirements, listCriteria, type Checklist, type Criterion, type RequirementSuggestion } from "@/lib/evaluation-api";
import { fill, formatDay, formatINR } from "@/lib/format";
import { pageLink } from "@/lib/page-link";
import { listDocuments, type TenderView } from "@/lib/tenders-api";

const PERCENTS = [["one_work_percent", 1], ["two_works_percent", 2], ["three_works_percent", 3]] as const;
const amount = (value: unknown) => formatINR(Number(value)).replace("₹", "");

/** Step 2: what will be checked. Confirming it starts the verification. */
export async function ChecklistStep({
  locale,
  fields,
  tender,
  checklist,
  canEdit,
  aiCompares,
}: {
  locale: Locale;
  fields: { locale: string; tender_id: string; bid_id: string };
  tender: TenderView;
  checklist: Checklist | null;
  canEdit: boolean;
  aiCompares: boolean;
}) {
  const [dict, reading, papersOfTender] = await Promise.all([getDictionary(), getRequirements(tender.id), listDocuments(tender.id)]);
  const criteria = await listCriteria(tender.id); // after the papers: their completion period sets some limits
  const f = dict.flow;
  const c = dict.bidPage.checklist;
  const l = c.limits;
  const docLabel = (t: string) => (t in dict.docTypes ? dict.docTypes[t as keyof typeof dict.docTypes] : t);

  // The tender gives two values for these: the row must not look finished
  const unclear = new Set(reading.suggestions.filter((s) => s.unclear).map((s) => s.kind));

  /** "Notice p. 1", opening that page with the words marked. */
  function link(place: { document_id: string; page: number | null; quote?: string | null }, page = place.page ?? 1): PlaceLink {
    const kind = papersOfTender.find((d) => d.id === place.document_id)?.doc_type;
    const name = kind && kind in c.papers ? c.papers[kind as keyof typeof c.papers] : c.papers.other;
    return {
      href: pageLink(locale, tender.id, { document_id: place.document_id, page }, page === place.page ? [place.quote] : []),
      label: `${name} ${fill(c.page, { n: page })}`,
    };
  }

  const papers = reading.papers;

  /** How a value was calculated, or where else it was found. */
  function notes(row: Criterion): ChecklistRow["notes"] {
    const found: ChecklistRow["notes"] = [];
    const exemption = row.nit_evidence?.exemption;
    const yearly = row.check === "maximum_turnover" || row.check === "average_turnover" ? papers.yearly : null;
    if (exemption) found.push({ text: f.checklist.exemptionFrom, place: link(exemption) });
    if (yearly && papers.yearly_value) {
      found.push({
        text: fill(papers.days ? f.checklist.yearly : f.checklist.yearlyMonths, {
          cost: formatINR(tender.estimatedCost), days: papers.days ?? "", months: papers.months ?? "", value: formatINR(papers.yearly_value),
        }),
        place: link(yearly),
      });
    }
    return found;
  }

  /** The amounts the tender prints, if the officer must choose or the checklist has another. */
  function choices(row: Criterion): ChecklistRow["choices"] {
    const amounts = (row.check === "tender_fee" ? papers.tender_fee : row.check === "earnest_money" ? papers.earnest_money : null) ?? [];
    const known = amounts.some((one) => one.value === row.params.required_amount);
    if (known && (checklist || amounts.length === 1)) return []; // chosen when it was confirmed
    return amounts.map((one) => ({ value: one.value, places: one.pages.map((page) => link(one, page)) }));
  }

  /** Values the tender prints; the row offers them when the checklist has others. */
  function offer(row: Criterion): ChecklistRow["offer"] {
    if ((row.check === "verified_experience" || row.check === "similar_works") && papers.works) {
      return { values: papers.works.params, place: link(papers.works) };
    }
    if ((row.check === "maximum_turnover" || row.check === "average_turnover") && papers.yearly) {
      return { values: { percent_of: "yearly_value" }, place: link(papers.yearly) };
    }
    return null;
  }

  /** The limit of a check in a few words; what is not known yet is left out. */
  function limit(row: Criterion): string {
    const { params, thresholds } = row;
    const closing = tender.bidEnd && formatDay(tender.bidEnd);
    const deadline = typeof params.payment_deadline === "string" ? formatDay(params.payment_deadline.slice(0, 10)) : closing;
    const validOn = closing && fill(l.validOn, { date: closing });
    const years = (name: string) => typeof params[name] === "number" && fill(l.years, { n: Number(params[name]) });
    const parts: Record<string, () => (string | false | null | undefined)[]> = {
      licence_valid: () => [validOn],
      supervisor_certificate: () => [validOn],
      pwd_registration: () => [Boolean(params.required_class) && fill(l.classOrAbove, { class: String(params.required_class) }), validOn],
      tender_fee: () => [params.required_amount === 0 ? l.noFee : params.required_amount != null && `≥ ${amount(params.required_amount)}`, params.required_amount !== 0 && deadline && fill(l.paidBy, { date: deadline })],
      earnest_money: () => [
        params.required_amount != null && `≥ ${amount(params.required_amount)}`, deadline && fill(l.paidBy, { date: deadline }),
        params.exemption_allowed === "yes" ? l.exemption : params.exemption_allowed === "no" && l.noExemption,
      ],
      average_turnover: () => [thresholds.min_average_turnover_inr != null && `≥ ${amount(thresholds.min_average_turnover_inr)}`, years("turnover_years")],
      maximum_turnover: () => [thresholds.min_turnover_in_one_year_inr != null && `≥ ${amount(thresholds.min_turnover_in_one_year_inr)}`, l.inOneYear, years("turnover_years")],
      bid_capacity: () => [params.M != null && `M = ${params.M}`, typeof thresholds.N_years === "number" && `N = ${Number(thresholds.N_years.toFixed(2))}`],
      gst_registration: () => [l.gstin],
      pan: () => [l.inName],
      required_documents: () => [fill(f.documentsNeeded, { documents: row.evidence_doc_types.map(docLabel).join(", ") })],
    };
    const works = () => [
      ...PERCENTS.map(([name, n]) => params[name] != null && fill(n === 1 ? l.oneWork : l.works, { n, percent: Number(params[name]) })),
      years("similar_work_lookback_years"),
      typeof params.similar_work_definition === "string" && params.similar_work_definition,
    ];
    const said = row.check === null ? [row.rule_text ?? f.youCheck]
      : row.check === "similar_works" || row.check === "verified_experience" ? works() : (parts[row.check]?.() ?? []);
    const text = said.filter(Boolean).join(" · ");
    return text.charAt(0).toUpperCase() + text.slice(1);
  }

  function row(one: Criterion): ChecklistRow {
    const sentences: Record<string, string> = f.sentences;
    const read = one.nit_evidence?.page ? link(one.nit_evidence) : one.clause ? link(one.clause) : null;
    return {
      id: one.id,
      code: one.code,
      title: checkTitle(one, f.checkNames, locale),
      limit: limit(one),
      figures: ["average_turnover", "maximum_turnover"].includes(one.check ?? ""),
      from: read ?? (one.source === "manual" ? c.byOfficer : c.template),
      names: [...((one.check && sentences[one.check]) || "").matchAll(/\{(\w+)\}/g)].map((m) => m[1]),
      params: one.params,
      choices: choices(one),
      offer: offer(one),
      notes: notes(one),
      unclear: one.check !== null && unclear.has(one.check),
      standard: one.needs_verification
        ? (one.nit_evidence?.from_template ?? ["template"]).filter((name) => name !== "exemption_allowed" || !one.nit_evidence?.exemption)
        : [],
    };
  }

  // "C1–C8", when the codes are the template's own
  const own = criteria.filter((one) => /^C\d+$/.test(one.code)).map((one) => one.code);
  const codes = own.length > 1 ? ` (${own[0]}–${own[own.length - 1]})` : "";
  const intro = (
    <>
      <div className="bd-intro">
        <b>{c.introTitle}</b>
        <span>{rich(reading.status === "succeeded" ? c.intro : c.introNoAi, { codes, input: <b>{c.states.input}</b> })}</span>
      </div>
      {checklist && !checklist.sources_current && <p className="bd-warn" role="status">{dict.verification.sourcesChanged}</p>}
    </>
  );

  const canRead = canEdit && reading.ai_on && reading.has_files && !reading.running && (reading.status !== "succeeded" || !reading.current);
  const reader = canRead && (
    <section className="bd-confirm">
      <span role="status">{readingText(dict, reading)}</span>
      <BidAction action={readRequirements} fields={fields} label={reading.job_id ? dict.requirements.readAgain : dict.requirements.read}
        confirm={dict.requirements.readConfirm} buttonClass="rg-btn2 rg-small" errors={dict.actionErrors} />
    </section>
  );
  const more = <More dict={dict} fields={fields} reading={reading} canEdit={canEdit} canRead={canRead} rowOf={(s) => ({
    key: s.key, title: s.title, unclear: s.unclear || s.conditional || !s.quote_checked, place: link(s), quote: s.quote,
  })} />;

  if (criteria.length === 0) {
    return (
      <div className="bd bd-two">
        <div className="bd-main">
          {intro}
          <section className="rg-section bd-empty">
            <p>{f.noChecklist}</p>
            {canEdit && <BidAction action={openChecklist} fields={fields} label={f.makeChecklist} buttonClass="rg-btn" errors={dict.actionErrors} />}
          </section>
          {more}
        </div>
        {reader && <aside className="bd-side">{reader}</aside>}
      </div>
    );
  }
  return (
    <ChecklistForm
      fields={fields}
      rows={criteria.map(row)}
      closing={tender.bidEndInput}
      closingPlace={papers.closing ? { ...link(papers.closing), value: papers.closing.value } : null}
      yearlyValue={papers.yearly_value ?? null}
      confirmed={checklist && { version: checklist.version, current: checklist.sources_current }}
      canEdit={canEdit}
      aiCompares={aiCompares}
      intro={intro}
      more={more}
      reader={reader}
      texts={c}
      words={f.checklist}
      paramNames={dict.paramNames}
      errors={dict.actionErrors}
    />
  );
}

/** How far the AI's reading of the tender papers is; null if there is nothing to say. */
function readingText(dict: Awaited<ReturnType<typeof getDictionary>>, reading: Awaited<ReturnType<typeof getRequirements>>): string | null {
  const c = dict.bidPage.checklist;
  const r = dict.requirements;
  if (reading.running) return fill(r.reading, { n: reading.progress });
  if (reading.status === "succeeded") {
    if (!reading.current) return r.filesChanged;
    return reading.suggestions.every((s) => s.added) ? c.nothingMore : null;
  }
  return reading.job_id ? r.failed : reading.ai_on ? c.notRead : c.aiOffTender;
}

/** What else the AI found in the tender papers, or how far its reading is. The button that
 *  starts the reading is in the column on the right, with its text. */
function More({
  dict,
  fields,
  reading,
  canEdit,
  canRead,
  rowOf,
}: {
  dict: Awaited<ReturnType<typeof getDictionary>>;
  fields: { locale: string; tender_id: string; bid_id: string };
  reading: Awaited<ReturnType<typeof getRequirements>>;
  canEdit: boolean;
  canRead: boolean;
  rowOf: (s: RequirementSuggestion) => FoundRow;
}) {
  const c = dict.bidPage.checklist;
  const r = dict.requirements;
  const done = reading.status === "succeeded";
  const open = reading.suggestions.filter((s) => !s.added);
  const say = canRead ? null : readingText(dict, reading);
  const found = done && open.length > 0 && reading.job_id !== null;
  if (!say && !found) return null;
  return (
    <section className="rg-section" aria-labelledby="more-title">
      <RefreshWhile running={reading.running} everyMs={4000} />
      <div className="rg-head"><h2 id="more-title">{c.moreTitle}</h2></div>
      {say && (
        <div className="bd-empty">
          <p role="status">{say}</p>
        </div>
      )}
      {done && open.length > 0 && reading.job_id && (
        <MoreRequirements key={reading.job_id} fields={fields} jobId={reading.job_id} canEdit={canEdit && reading.current}
          rows={open.filter((s) => s.listed).map(rowOf)} general={open.filter((s) => !s.listed).map(rowOf)}
          generalTitle={fill(r.general, { n: open.filter((s) => !s.listed).length })} unclear={c.unclear} selectAll={c.selectAll} errors={dict.actionErrors} />
      )}
    </section>
  );
}
