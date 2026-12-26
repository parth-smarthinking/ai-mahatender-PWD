import Link from "next/link";
import { notFound } from "next/navigation";

import { BidAction } from "@/components/bid/bid-action";
import { BidHeader, type Step } from "@/components/bid/bid-header";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getCurrentUser } from "@/lib/auth";
import { getTenderById as getTender } from "@/lib/tenders-api";
import { finalizeBid } from "@/lib/evaluation-actions";
import { CRITERIA_EDITABLE, OPEN_BID, getBidEvaluation, getBidProgress, getChecklist } from "@/lib/evaluation-api";
import { fill } from "@/lib/format";
import { getShortfall } from "@/lib/shortfall-api";
import { toReview } from "@/lib/signatures";
import { getSignatures } from "@/lib/signatures-api";
import { documentIsPending, listBids, listDocuments } from "@/lib/tenders-api";

import { ChecklistStep } from "./checklist-step";
import { LegacyBid } from "./legacy-bid";
import { ResultsStep } from "./results-step";
import { SignaturesStep } from "./signatures-step";
import { UploadStep } from "./upload-step";

import "@/components/bid/bid.css";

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

  const [documents, shortfall, progress, signatures, bids] = await Promise.all([
    listDocuments(id, bidId), getShortfall(id, bidId), getBidProgress(id, bidId), getSignatures(id, bidId), listBids(id),
  ]);
  const about = bids.find((b) => b.id === bidId);
  if (!about) notFound();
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

  // Finalising: only when every item is decided, and nothing changed since
  const d = dict.decision;
  const h = dict.bidPage.header;
  const signaturesLeft = toReview(signatures);
  const inOrder = !stale && verified && checklist?.sources_current === true && !bid.ai_check?.running;
  const waits = isFinal && !stale ? d.closed
    : bid.bid_status === "shortfall" ? h.shortfallOpen
    : !inOrder ? h.verifyFirst
    : bid.undecided.length > 0 ? h.decideFirst : null;
  const canRaise = canVerify && !shortfall && bid.results.length > 0
    && ["submitted", "under_evaluation", "clarification_requested"].includes(bid.bid_status);

  return (
    <>
      <BidHeader
        dict={dict}
        locale={locale}
        tender={tender}
        bid={about}
        status={bid.bid_status}
        again={isFinal && stale}
        current={step}
        steps={{
          upload: { href: here("upload"), done: canContinue },
          checklist: { href: canContinue ? here("checklist") : undefined, done: bid.results.length > 0 },
          signatures: {
            href: signatures && documents.length > 0 ? here("signatures") : undefined,
            done: signatures?.state === "done" && signatures.signatures.length > 0 && signaturesLeft === 0,
          },
          results: { href: verified ? here("results") : undefined, done: isFinal && !stale },
        }}
        actions={
          <>
            {(shortfall || canRaise) && (
              <Link href={`${base}/bids/${bidId}/shortfall`} className="rg-btn2">{shortfall ? dict.shortfall.panelTitle : h.raise}</Link>
            )}
            {canVerify && (
              <BidAction action={finalizeBid} fields={fields} label={h.finalise} buttonClass="rg-btn" disabled={waits !== null} title={waits ?? undefined} errors={dict.actionErrors}
                confirm={[signaturesLeft > 0 && fill(f.signatures.finalWarning, { n: signaturesLeft }), fill(d.finalizeConfirm, { result: dict.overall[bid.suggested] })].filter(Boolean).join(" ")} />
            )}
          </>
        }
      />
      {step === "upload" && (
        <div className="mt-5">
          <UploadStep dict={dict} fields={fields} documents={documents} canEdit={canVerify} needsId={needsId}
            progress={progress} canContinue={canContinue} bidderAi={bid.bidder_ai === true}
            canDelete={OPEN_BID.includes(bid.bid_status)} />
        </div>
      )}
      {step === "checklist" && (
        <ChecklistStep locale={locale} fields={fields} tender={tender} checklist={checklist}
          canEdit={canVerify && CRITERIA_EDITABLE.includes(tender.status)} aiCompares={bid.bidder_ai === true} />
      )}
      {step === "signatures" && signatures && (
        <SignaturesStep dict={dict} fields={fields} list={signatures} documents={documents}
          canDecide={canVerify && OPEN_BID.includes(bid.bid_status)} resultsHref={verified ? here("results") : undefined} />
      )}
      {step === "results" && (
        <ResultsStep dict={dict} locale={locale} fields={fields} bid={bid} progress={progress} canVerify={canVerify}
          checklistCurrent={checklist?.sources_current === true} filesReady={canContinue} checklistHref={here("checklist")} documents={documents}
          signaturesLeft={signaturesLeft} signaturesHref={here("signatures")} />
      )}
    </>
  );
}
