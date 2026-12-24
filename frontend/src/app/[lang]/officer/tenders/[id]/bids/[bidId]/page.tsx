import { notFound } from "next/navigation";

import { IdTag, PageHeader } from "@/components/page-header";
import { ShortfallPanel } from "@/components/shortfall/shortfall-panel";
import { BidStateBadge, Pill } from "@/components/status-badge";
import { StepBar, type Step } from "@/components/verification/step-bar";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getCurrentUser } from "@/lib/auth";
import { getTender } from "@/lib/data";
import { CRITERIA_EDITABLE, OPEN_BID, getBidEvaluation, getBidProgress, getChecklist } from "@/lib/evaluation-api";
import { getShortfall } from "@/lib/shortfall-api";
import { toReview } from "@/lib/signatures";
import { getSignatures } from "@/lib/signatures-api";
import { documentIsPending, listDocuments } from "@/lib/tenders-api";

import { ChecklistStep } from "./checklist-step";
import { LegacyBid } from "./legacy-bid";
import { ResultsStep } from "./results-step";
import { SignaturesStep } from "./signatures-step";
import { UploadStep } from "./upload-step";

export async function generateMetadata({ params }: PageProps<"/[lang]/officer/tenders/[id]/bids/[bidId]">) {
  const { id, bidId } = await params;
  return { title: (await getBidEvaluation(id, bidId))?.company ?? "Bid" };
}

/** One bidder in four steps: upload the files, confirm the checklist, check the signatures, see the results. */
export default async function BidPage({
  params,
  searchParams,
}: PageProps<"/[lang]/officer/tenders/[id]/bids/[bidId]">) {
  const [{ id, bidId }, query] = await Promise.all([params, searchParams]);
  const [dict, locale, user, tender, bid] = await Promise.all([
    getDictionary(),
    getLocale(),
    getCurrentUser(),
    getTender(id),
    getBidEvaluation(id, bidId),
  ]);
  if (!tender || !bid) notFound();
  const checklist = await getChecklist(id);
  if (!checklist && !CRITERIA_EDITABLE.includes(tender.status)) return <LegacyBid id={id} bidId={bidId} />;

  const [documents, shortfall, progress, signatures] = await Promise.all([
    listDocuments(id, bidId), getShortfall(id, bidId), getBidProgress(id, bidId), getSignatures(id, bidId),
  ]);
  const f = dict.flow;
  const base = `/${locale}/officer/tenders/${id}`;
  const here = (step: Step) => `${base}/bids/${bidId}?step=${step}`;
  const fields = { locale, tender_id: id, bid_id: bidId };
  const isOfficer = user?.role === "admin" || user?.role === "tender_officer";
  const canVerify = isOfficer && bid.bid_status !== "withdrawn" && !["cancelled", "awarded"].includes(tender.status);
  const needsId = !bid.official_bid_id;
  const canContinue =
    documents.length > 0 && !documents.some((doc) => documentIsPending(doc) || (doc.status === "processed" && !doc.doc_type));
  // Verified before, even if the checklist has changed since
  const verified = bid.results.length > 0 || !["submitted", "withdrawn"].includes(bid.bid_status);
  const isFinal = bid.bid_status === "qualified" || bid.bid_status === "disqualified";
  const stale = verified && (bid.verification_dirty || bid.results.length === 0);

  const asked = query.step;
  const step: Step =
    asked === "upload" ? "upload"
    : asked === "checklist" && canContinue ? "checklist"
    : asked === "signatures" && signatures && documents.length > 0 ? "signatures"
    : asked === "results" && verified ? "results"
    : verified && asked === undefined ? "results" : "upload";

  return (
    <>
      <PageHeader
        back={{ href: base, label: f.allBidders }}
        eyebrow={
          <>
            <IdTag>{tender.reference}</IdTag>
            {bid.official_bid_id && <IdTag>{bid.official_bid_id}</IdTag>}
            {isFinal && stale ? (
              <Pill tone="warning" label={f.bidState.again} />
            ) : (
              <BidStateBadge status={bid.bid_status} label={dict.bidStatus[bid.bid_status]} />
            )}
          </>
        }
        title={bid.company}
      />
      <StepBar
        label={f.steps.label}
        current={step}
        steps={[
          { id: "upload", label: f.steps.upload, href: here("upload"), done: canContinue },
          { id: "checklist", label: f.steps.checklist, href: canContinue ? here("checklist") : undefined, done: bid.results.length > 0 },
          { id: "signatures", label: f.steps.signatures, href: signatures && documents.length > 0 ? here("signatures") : undefined,
            done: signatures?.state === "done" && signatures.signatures.length > 0 && toReview(signatures) === 0 },
          { id: "results", label: f.steps.results, href: verified ? here("results") : undefined, done: isFinal && !stale },
        ]}
      />
      {shortfall && <ShortfallPanel dict={dict} fields={fields} shortfall={shortfall} canEdit={canVerify} />}
      {step === "upload" && (
        <UploadStep dict={dict} fields={fields} documents={documents} canEdit={canVerify} needsId={needsId}
          progress={progress} canContinue={canContinue} bidderAi={bid.bidder_ai === true}
          canDelete={OPEN_BID.includes(bid.bid_status)} />
      )}
      {step === "checklist" && (
        <ChecklistStep locale={locale} fields={fields} tender={tender} checklist={checklist}
          canEdit={canVerify && CRITERIA_EDITABLE.includes(tender.status)} />
      )}
      {step === "signatures" && signatures && (
        <SignaturesStep dict={dict} fields={fields} list={signatures} documents={documents}
          canDecide={canVerify && OPEN_BID.includes(bid.bid_status)} />
      )}
      {step === "results" && (
        <ResultsStep dict={dict} locale={locale} fields={fields} bid={bid} progress={progress} canVerify={canVerify}
          checklistCurrent={checklist?.sources_current === true} filesReady={canContinue} checklistHref={here("checklist")} documents={documents}
          signaturesLeft={toReview(signatures)} signaturesHref={here("signatures")}
          canRaiseShortfall={canVerify && !shortfall && ["submitted", "under_evaluation", "clarification_requested"].includes(bid.bid_status)} />
      )}
    </>
  );
}
