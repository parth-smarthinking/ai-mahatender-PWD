import { Info } from "lucide-react";
import Link from "next/link";

import { ActionButton } from "@/components/action-button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { AddRequirement, ChecklistForm, type ChecklistRow, type PlaceLink } from "@/components/verification/checklist-form";
import { TenderRequirements } from "@/components/verification/tender-requirements";
import type { Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { openChecklist } from "@/lib/evaluation-actions";
import { TECHNICAL_DOC_TYPES, getRequirements, listCriteria, type Checklist, type Criterion, type PaperPlace } from "@/lib/evaluation-api";
import { fill, formatDate, formatINR } from "@/lib/format";
import { pageLink } from "@/lib/page-link";
import type { TenderView } from "@/lib/tenders-api";

/** Step 2: what will be checked, in plain sentences. Confirming it starts the verification. */
export async function ChecklistStep({
  locale,
  fields,
  tender,
  checklist,
  canEdit,
}: {
  locale: Locale;
  fields: { locale: string; tender_id: string; bid_id: string };
  tender: TenderView;
  checklist: Checklist | null;
  canEdit: boolean;
}) {
  const [dict, reading] = await Promise.all([getDictionary(), getRequirements(tender.id)]);
  const criteria = await listCriteria(tender.id); // after the papers: their completion period sets some limits
  const f = dict.flow;
  const docLabel = (t: string) => (t in dict.docTypes ? dict.docTypes[t as keyof typeof dict.docTypes] : t);

  // The tender gives two values for these: the row must not look finished
  const unclear = new Set(reading.suggestions.filter((s) => s.unclear).map((s) => s.kind));

  const papers = reading.papers;
  const link = (place: PaperPlace, page = place.page): PlaceLink => ({
    href: pageLink(locale, tender.id, { document_id: place.document_id, page }, [place.quote]),
    label: fill(dict.decision.page, { n: page }),
    quote: page === place.page ? place.quote : null, // the words are the first page's
  });

  /** How a value was calculated, or where else it was found. */
  function notes(c: Criterion): ChecklistRow["notes"] {
    const found: ChecklistRow["notes"] = [];
    const exemption = c.nit_evidence?.exemption;
    const yearly = c.check === "maximum_turnover" || c.check === "average_turnover" ? papers.yearly : null;
    if (exemption) found.push({ text: f.checklist.exemptionFrom, place: link(exemption) });
    if (yearly && papers.yearly_value) {
      found.push({
        text: fill(papers.days ? f.checklist.yearly : f.checklist.yearlyMonths, {
          cost: formatINR(tender.estimatedCost), days: papers.days ?? "", months: papers.months ?? "", value: formatINR(papers.yearly_value),
        }),
        place: link(yearly),
      });
    }
    if (c.check === "bid_capacity" && typeof c.thresholds.N_years === "number") {
      const years = c.thresholds.N_years.toFixed(2);
      found.push({
        text: papers.days ? fill(f.checklist.capacityDays, { years, days: papers.days }) : fill(f.checklist.capacity, { years }),
        place: null,
      });
    }
    return found;
  }

  /** The amounts the tender prints, if the officer must choose or the checklist has another. */
  function choices(c: Criterion): ChecklistRow["choices"] {
    const amounts = (c.check === "tender_fee" ? papers.tender_fee : c.check === "earnest_money" ? papers.earnest_money : null) ?? [];
    const known = amounts.some((amount) => amount.value === c.params.required_amount);
    if (known && (checklist || amounts.length === 1)) return []; // chosen when it was confirmed
    return amounts.map((amount) => ({ value: amount.value, places: amount.pages.map((page) => link(amount, page)) }));
  }

  /** Values the tender prints; the row offers them when the checklist has others. */
  function offer(c: Criterion): ChecklistRow["offer"] {
    if ((c.check === "verified_experience" || c.check === "similar_works") && papers.works) {
      return { values: papers.works.params, place: link(papers.works) };
    }
    if ((c.check === "maximum_turnover" || c.check === "average_turnover") && papers.yearly) {
      return { values: { percent_of: "yearly_value" }, place: link(papers.yearly) };
    }
    return null;
  }

  function row(c: Criterion): ChecklistRow {
    const sentences: Record<string, string> = f.sentences;
    const deadline = typeof c.params.payment_deadline === "string" ? c.params.payment_deadline : null;
    const documents = c.evidence_doc_types.map(docLabel).join(", ");
    return {
      id: c.id,
      title: c.title,
      // Braces in an officer's own title are text, not a box to fill in
      sentence: (c.check && sentences[c.check]) || c.title.replace(/[{}]/g, ""),
      detail:
        c.check === "required_documents"
          ? fill(f.documentsNeeded, { documents })
          : c.check === null
            ? (c.rule_text ?? f.youCheck)
            : deadline
              ? fill(f.paymentDeadline, { date: formatDate(deadline.slice(0, 10), locale) })
              : null,
      proof: c.nit_evidence?.page
        ? {
            href: pageLink(locale, tender.id, c.nit_evidence, [c.nit_evidence.quote]),
            label: fill(dict.decision.page, { n: c.nit_evidence.page }),
            quote: c.nit_evidence.quote,
          }
        : null,
      params: c.params,
      choices: choices(c),
      offer: offer(c),
      notes: notes(c),
      unclear: c.check !== null && unclear.has(c.check),
      standard: c.needs_verification
        ? (c.nit_evidence?.from_template ?? ["template"]).filter((name) => name !== "exemption_allowed" || !c.nit_evidence?.exemption)
        : [],
    };
  }

  // The next free code R1, R2 ... for a requirement the officer adds
  const codes = new Set(criteria.map((c) => c.code));
  let next = 1;
  while (codes.has(`R${next}`)) next++;

  return (
    <div className="space-y-6">
      <TenderRequirements locale={locale} tenderId={tender.id} canEdit={canEdit} />
      <Card>
        <CardHeader>
          <CardTitle>{f.checklistTitle}</CardTitle>
          <CardDescription className="text-[15px]">
            {checklist ? f.sameChecklist : f.firstChecklist}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          {checklist && !checklist.sources_current && (
            <p className="flex items-start gap-2 rounded-xl bg-warning-soft p-3 text-sm text-warning">
              <Info className="mt-0.5 size-4 shrink-0" aria-hidden />
              {dict.verification.sourcesChanged}
            </p>
          )}
          {criteria.length === 0 ? (
            canEdit ? (
              <ActionButton action={openChecklist} fields={fields} label={f.makeChecklist} errors={dict.actionErrors} />
            ) : (
              <p className="text-muted-foreground">{f.noChecklist}</p>
            )
          ) : (
            <ChecklistForm
              fields={fields}
              rows={criteria.map(row)}
              closing={tender.bidEndInput}
              closingPlace={papers.closing ? { ...link(papers.closing), value: papers.closing.value } : null}
              estimatedCost={tender.estimatedCost}
              yearlyValue={papers.yearly_value ?? null}
              canEdit={canEdit}
              paramNames={dict.paramNames}
              labels={f.checklist}
              errors={dict.actionErrors}
            />
          )}
        </CardContent>
      </Card>
      {canEdit && criteria.length > 0 && (
        <>
          {/* A new code after each save gives an empty form */}
          <AddRequirement
            key={`R${next}`}
            fields={fields}
            code={`R${next}`}
            docTypes={TECHNICAL_DOC_TYPES.map((t) => ({ value: t, label: docLabel(t) }))}
            labels={f.addRequirement}
            errors={dict.actionErrors}
          />
          <Link className="block text-sm text-muted-foreground underline" href={`/${locale}/officer/tenders/${tender.id}/criteria`}>
            {f.advanced}
          </Link>
        </>
      )}
    </div>
  );
}
