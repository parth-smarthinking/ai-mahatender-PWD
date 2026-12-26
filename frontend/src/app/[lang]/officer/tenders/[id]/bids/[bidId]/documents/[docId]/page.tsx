import { notFound } from "next/navigation";

import { DocViewer, type ReadValue } from "@/components/bid/doc-viewer";
import { DocTypeSelect } from "@/components/verification/doc-type-select";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getCurrentUser } from "@/lib/auth";
import { checkedText } from "@/lib/checked-value";
import { getBidEvaluation, TECHNICAL_DOC_TYPES } from "@/lib/evaluation-api";
import { fill } from "@/lib/format";
import { documentIsPending, hasExtraction, listDocuments } from "@/lib/tenders-api";

import "@/components/bid/bid.css";

type Props = PageProps<"/[lang]/officer/tenders/[id]/bids/[bidId]/documents/[docId]">;

/** The values an officer may type for each kind of document (backend FACT_FIELDS), under the
 *  name the AI's reading has; the backend asks for two of them by another name. */
const CORRECTABLE: Record<string, string[]> = {
  electrical_contractor_licence: ["valid_upto"],
  supervisor_competency_certificate: ["valid_upto"],
  pwd_registration_certificate: ["category", "class", "valid_upto"],
  gst_registration_certificate: ["gstin"],
  pan_details: ["pan", "name"],
  bid_capacity_statement: ["max_turnover_inr", "total_commitments_inr"],
  work_completion_certificate: ["name_of_work", "work_order_number", "completed_value_inr", "completion_date"],
};
const ASKED_AS: Record<string, string> = { class: "registration_class", work_order_number: "work_reference" };
const SAVED_AS: Record<string, string> = { work_order_number: "work_reference" };
const DATES = ["valid_upto", "completion_date"];

async function load(params: Props["params"]) {
  const [{ id, bidId, docId }, dict] = await Promise.all([params, getDictionary()]);
  const documents = await listDocuments(id, bidId);
  const doc = documents.find((d) => d.id === docId);
  if (!doc) return undefined;
  const type = doc.doc_type ? (dict.docTypes[doc.doc_type as keyof typeof dict.docTypes] ?? doc.doc_type) : null;
  return { id, bidId, dict, doc, type, file: documents.find((d) => d.id === doc.part_of) ?? doc };
}

export async function generateMetadata({ params }: Props) {
  const found = await load(params);
  return { title: found?.type ?? found?.doc.original_filename ?? "Document" };
}

/** One document of a bidder: its pages beside the values the AI read from it. */
export default async function DocumentPage({ params }: Props) {
  const [found, locale, user] = await Promise.all([load(params), getLocale(), getCurrentUser()]);
  if (!found) notFound();
  const { id, bidId, dict, doc, type, file } = found;
  const bid = await getBidEvaluation(id, bidId);
  if (!bid) notFound();
  const t = dict.bidPage.viewer;
  const v = dict.flow.viewer;
  const total = file.quality.pages ?? 1;
  const from = doc.page_from ?? 1;
  const to = doc.page_to ?? total;
  const isOfficer = user?.role === "admin" || user?.role === "tender_officer";
  const canEdit = isOfficer && bid.bid_status !== "withdrawn";
  const read = hasExtraction(doc) ? doc.extracted : null;
  const own = doc.reviewed_facts.fields ?? {}; // typed by an officer: these count
  const names: Record<string, string> = dict.fieldNames;
  const answers = { yes: dict.verification.yes, no: dict.verification.no };
  const say = (name: string, value: Parameters<typeof checkedText>[1]) => checkedText(name, value, locale, answers)?.replaceAll("; ", " · ") ?? null;

  const values: ReadValue[] = Object.entries(read?.fields ?? {})
    .filter(([name, f]) => (f.value !== null && f.value !== "") || read?.low_confidence_fields.includes(name))
    .map(([name, f]) => {
      const typed = own[SAVED_AS[name] ?? name];
      const unsure = typed === undefined && (read?.low_confidence_fields.includes(name) ?? false);
      const before = say(name, f.corrected_from);
      return {
        name,
        label: names[name] ?? name,
        value: say(name, typed ?? f.value),
        figures: name.endsWith("_inr") || name === "turnover_by_fy",
        page: f.page ?? from,
        quote: f.quote,
        sure: unsure ? [fill(t.confidence, { n: f.confidence.toFixed(2) }), (read?.ai.models.length ?? 0) > 1 && t.readTwice].filter(Boolean).join(" · ") : null,
        note: typed !== undefined ? fill(t.typedByOfficer, { value: say(name, f.value) ?? "–" }) : before ? `${v.corrected} ${before}` : undefined,
        correct: unsure && canEdit && (f.value === null || f.value === "")
          ? {
              field: doc.doc_type && CORRECTABLE[doc.doc_type]?.includes(name) ? (ASKED_AS[name] ?? name) : null,
              type: DATES.includes(name) ? ("date" as const) : name.endsWith("_inr") ? ("number" as const) : ("text" as const),
            }
          : undefined,
      };
    });

  const verified = bid.results.length > 0 || !["submitted", "withdrawn"].includes(bid.bid_status);
  const changeable = canEdit && !doc.part_of && doc.status === "processed" && !documentIsPending(doc) && doc.doc_type !== "merged_file";
  return (
    <DocViewer
      key={doc.id}
      documentId={doc.id}
      filename={file.original_filename}
      info={[type, bid.company, doc.part_of ? fill(dict.flow.merged.pages, { from, to }) : total === 1 ? t.onePage : fill(t.pageCount, { n: total }), file.quality.needs_ocr && t.scanned].filter(Boolean).join(" · ")}
      back={{ href: `/${locale}/officer/tenders/${id}/bids/${bidId}`, label: verified ? t.backToResults : v.back }}
      pages={Array.from({ length: Math.max(1, to - from + 1) }, (_, i) => from + i)}
      total={total}
      firstPage={from}
      type={
        <div className="bd-field">
          <span aria-hidden>{t.type}</span>
          {changeable ? (
            <DocTypeSelect fields={{ locale, tender_id: id, bid_id: bidId, document_id: doc.id }} value={doc.doc_type} className="bd-typeSelect"
              options={TECHNICAL_DOC_TYPES.map((one) => ({ value: one, label: dict.docTypes[one] }))}
              labels={{ docType: t.type, choose: dict.flow.state.chooseType }} errors={dict.actionErrors} />
          ) : (
            <select suppressHydrationWarning disabled aria-label={t.type} className="bd-typeSelect"><option>{type ?? "–"}</option></select>
          )}
        </div>
      }
      values={values}
      fields={{ locale, tender_id: id, bid_id: bidId, document_id: doc.id }}
      texts={t}
      board={dict.flow.board}
      viewer={v}
      errors={dict.actionErrors}
    />
  );
}
