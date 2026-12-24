import { AlertTriangle, BarChart3, ChevronDown, Info, Loader2, Megaphone, Scale } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ActionButton } from "@/components/action-button";
import { AiExtraction } from "@/components/ai-extraction";
import { AutoRefresh } from "@/components/auto-refresh";
import { DocumentRow } from "@/components/document-row";
import { DocumentUploader } from "@/components/document-uploader";
import { ScrollToHash } from "@/components/scroll-to-hash";
import { Pill } from "@/components/status-badge";
import { TenderHeader } from "@/components/tender-header";
import { TenderRequirements } from "@/components/verification/tender-requirements";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getCurrentUser } from "@/lib/auth";
import { getTender, hasSample } from "@/lib/data";
import { publishTender } from "@/lib/evaluation-actions";
import { CRITERIA_EDITABLE, getChecklist } from "@/lib/evaluation-api";
import { fill, formatDate, formatINR } from "@/lib/format";
import { documentIsPending, hasExtraction, listBids, listDocuments, type DocumentWithAi } from "@/lib/tenders-api";

import { Bidders } from "./bidders";

const TENDER_DOC_TYPES = ["nit", "dtp", "corrigendum", "boq", "other"] as const;

export async function generateMetadata({ params }: PageProps<"/[lang]/officer/tenders/[id]">) {
  const tender = await getTender((await params).id);
  return { title: tender?.reference ?? "Tender" };
}

/** Live from the backend: the tender, its bids and every uploaded file (step 4 APIs). */
export default async function TenderPage({ params, searchParams }: PageProps<"/[lang]/officer/tenders/[id]">) {
  const { id } = await params;
  const [dict, locale, tender, user] = await Promise.all([getDictionary(), getLocale(), getTender(id), getCurrentUser()]);
  if (!tender) notFound(); // unknown, or another department's tender (the backend says 404)

  const [checklist, query] = await Promise.all([getChecklist(id), searchParams]);
  const d = dict.tenderDetail;
  const base = `/${locale}/officer/tenders/${id}`;
  const canEdit = user?.role === "admin" || user?.role === "tender_officer";
  const legacyEvaluation = !checklist && !CRITERIA_EDITABLE.includes(tender.status);
  const isOpen = !["cancelled", "awarded"].includes(tender.status);
  if (!legacyEvaluation && query.view !== "documents") {
    return (
      <Bidders
        tender={tender}
        locale={locale}
        canAdd={canEdit && isOpen}
        adding={query.view === "add"}
        officer={canEdit && user ? { fullName: user.fullName } : null}
      />
    );
  }
  // Below: the tender's own documents and facts. Tenders evaluated all bids at once, before
  // checklists existed, also list their bids here.
  const [bids, allDocuments] = await Promise.all([listBids(id), listDocuments(id)]);
  const documents = legacyEvaluation ? allDocuments : allDocuments.filter((doc) => !doc.bid_id);
  const preview = hasSample(tender.reference); // sample prices and reports for PWDE-2026-001

  const docLabel = (t: string | null) =>
    t && t in dict.docTypes ? dict.docTypes[t as keyof typeof dict.docTypes] : (t ?? dict.docTypes.other);
  const rowLabels = { status: dict.docStatus, ...dict.docCheck, ai: dict.aiDoc };
  const options = (types: readonly string[]) => types.map((t) => ({ value: t, label: docLabel(t) }));

  // One file with its AI reading (backend step 5)
  const renderDoc = (doc: DocumentWithAi) => {
    const state = doc.ai;
    const ex = hasExtraction(doc) ? doc.extracted : undefined;
    return (
      <DocumentRow
        key={doc.id}
        doc={doc}
        typeLabel={docLabel(doc.doc_type)}
        labels={rowLabels}
        ai={{
          state,
          typeLabel: ex ? docLabel(ex.classification.as) : undefined,
          confidence: ex?.classification.confidence,
          toReview: ex?.low_confidence_fields.length,
          issues: ex?.issues.length,
          mismatchLabel:
            ex && doc.doc_type && doc.doc_type !== ex.classification.as
              ? fill(dict.aiDoc.labelMismatch, { label: docLabel(doc.doc_type) })
              : undefined,
        }}
      >
        {ex && (
          <AiExtraction
            extraction={ex}
            uploadedAs={doc.doc_type}
            locale={locale}
            typeName={docLabel}
            fieldNames={dict.fieldNames}
            labels={dict.aiDoc}
          />
        )}
      </DocumentRow>
    );
  };
  const pendingCount = documents.filter(documentIsPending).length;

  const tenderDocs = documents.filter((doc) => !doc.bid_id);
  const docsByBid = new Map<string, DocumentWithAi[]>();
  for (const doc of documents) {
    if (doc.bid_id) docsByBid.set(doc.bid_id, [...(docsByBid.get(doc.bid_id) ?? []), doc]);
  }

  const facts = [
    { label: dict.common.estimatedCost, value: formatINR(tender.estimatedCost) },
    { label: dict.common.emd, value: tender.emd !== null ? formatINR(tender.emd) : "—" },
    { label: dict.common.completion, value: tender.completionMonths ? fill(dict.common.months, { n: tender.completionMonths }) : "—" },
    { label: dict.common.bidEnd, value: tender.bidEnd ? formatDate(tender.bidEnd, locale) : dict.tenders.noBidEnd },
    { label: dict.common.bids, value: String(bids.length) },
    { label: dict.common.documents, value: String(documents.length) },
  ];

  return (
    <>
      <TenderHeader
        tender={tender}
        locale={locale}
        active="overview"
        showEvaluation={legacyEvaluation}
        labels={{ back: dict.nav.tenders, status: dict.tenderStatus[tender.status], tabs: dict.tabs }}
        description={fill(dict.tenders.createdOn, { date: formatDate(tender.createdAt, locale) })}
        actions={
          <>
            {/* Draft -> published: only then can bidders see it and run their pre-check */}
            {canEdit && tender.status === "draft" && (
              <ActionButton
                action={publishTender}
                fields={{ locale, tender_id: id }}
                label={d.publish}
                icon={<Megaphone className="size-5" aria-hidden />}
                confirm={d.publishConfirm}
                errors={dict.actionErrors}
              />
            )}
            {preview && (
            <>
              <Button asChild size="lg" variant="outline">
                <Link href={`${base}/price`}>
                  <Scale className="size-5" aria-hidden />
                  {d.priceAnalysis}
                </Link>
              </Button>
              <Button asChild size="lg" variant="outline">
                <Link href={`/${locale}/officer/reports`}>
                  <BarChart3 className="size-5" aria-hidden />
                  {d.reports}
                </Link>
              </Button>
            </>
            )}
          </>
        }
      />

      <ScrollToHash />
      <div className="space-y-6">
        {!legacyEvaluation && (
          <Link className="block text-sm text-muted-foreground underline" href={`${base}/criteria`}>{dict.flow.advanced}</Link>
        )}
        {preview && (
          <p className="flex items-start gap-3 rounded-2xl bg-info-soft p-4 text-[15px] text-info">
            <Info className="mt-0.5 size-5 shrink-0" aria-hidden />
            {d.previewNote}
          </p>
        )}
        <AutoRefresh active={pendingCount > 0} label={fill(dict.aiDoc.autoRefresh, { n: pendingCount })} />
        {!canEdit && (
          <p className="flex items-start gap-3 rounded-2xl bg-muted p-4 text-[15px] text-muted-foreground">
            <Info className="mt-0.5 size-5 shrink-0" aria-hidden />
            {d.readOnly}
          </p>
        )}

        <Card>
          <CardHeader>
            <CardTitle>{d.keyFacts}</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="grid grid-cols-2 gap-x-6 gap-y-5 md:grid-cols-3">
              {facts.map((f) => (
                <div key={f.label}>
                  <dt className="text-sm text-muted-foreground">{f.label}</dt>
                  <dd className="mt-1 text-base font-semibold">{f.value}</dd>
                </div>
              ))}
            </dl>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>{d.tenderDocs}</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {tenderDocs.length === 0 ? (
              <p className="text-muted-foreground">{d.noDocs}</p>
            ) : (
              <ul className="divide-y">
                {tenderDocs.map(renderDoc)}
              </ul>
            )}
            {canEdit && <DocumentUploader tenderId={id} docTypes={options(TENDER_DOC_TYPES)} labels={dict.upload} />}
          </CardContent>
        </Card>
        {!legacyEvaluation && <TenderRequirements locale={locale} tenderId={id} canEdit={canEdit && CRITERIA_EDITABLE.includes(tender.status)} />}

        {legacyEvaluation && <section className="space-y-4">
          <h2 className="text-xl font-semibold">{d.bidsTitle}</h2>
          {bids.length === 0 && <p className="text-muted-foreground">{d.noBids}</p>}
          {bids.map((bid) => {
            const docs = docsByBid.get(bid.id) ?? [];
            const toReview = docs.filter((x) => hasExtraction(x) && (x.extracted.low_confidence_fields.length > 0 || x.extracted.issues.length > 0)).length;
            const pending = docs.filter(documentIsPending).length;
            const failed = docs.filter((x) => x.status === "failed").length;
            const meta = [bid.officialBidId, bid.pan && `PAN ${bid.pan}`, bid.submittedAt && fill(d.submittedOn, { date: formatDate(bid.submittedAt, locale) })]
              .filter(Boolean)
              .join(" · ");
            return (
              // <details>: each bidder folds open on click, so 5 bidders × 9 files stay readable
              <details key={bid.id} className="group/bid rounded-2xl border bg-card shadow-xs">
                <summary className="flex cursor-pointer list-none flex-wrap items-center gap-3 p-5 [&::-webkit-details-marker]:hidden">
                  <div className="min-w-0 flex-1">
                    <p className="font-semibold">{bid.company}</p>
                    {meta && <p className="text-sm text-muted-foreground">{meta}</p>}
                  </div>
                  <Pill tone="neutral" label={fill(d.docsCount, { n: docs.length })} />
                  {pending > 0 && <Pill tone="info" Icon={Loader2} label={fill(dict.aiDoc.readingSummary, { n: pending })} className="[&_svg]:animate-spin" />}
                  {toReview > 0 && <Pill tone="warning" Icon={AlertTriangle} label={fill(dict.aiDoc.toReview, { n: toReview })} />}
                  {failed > 0 && <Pill tone="danger" label={`${failed} ${dict.docStatus.failed}`} />}
                  <ChevronDown className="size-5 text-muted-foreground transition-transform group-open/bid:rotate-180" aria-hidden />
                </summary>
                <div className="space-y-4 border-t px-5 pt-2 pb-5">
                  {docs.length > 0 && (
                    <ul className="divide-y">
                      {docs.map(renderDoc)}
                    </ul>
                  )}
                  <Button asChild variant="outline">
                    <Link href={`${base}/bids/${bid.id}`}>{dict.flow.openBid}</Link>
                  </Button>
                </div>
              </details>
            );
          })}
        </section>}
      </div>
    </>
  );
}
