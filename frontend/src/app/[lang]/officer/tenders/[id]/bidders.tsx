import { UserPlus } from "lucide-react";
import Link from "next/link";

import { AddBidForm } from "@/components/add-bid-form";
import { BidderList } from "@/components/bidder-list";
import { ReportCard } from "@/components/reports/report-card";
import { type Tone } from "@/components/status-badge";
import { TenderHeader } from "@/components/tender-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { OPEN_BID, getTenderEvaluation, type BidEvaluation } from "@/lib/evaluation-api";
import { fill } from "@/lib/format";
import { documentIsPending, listBids, listDocuments, type DocumentWithAi, type TenderView } from "@/lib/tenders-api";

type BidState = "upload" | "checking" | "checklist" | "again" | "results" | "qualified" | "disqualified" | "clarification_requested" | "shortfall" | "withdrawn";

const toneOf: Record<BidState, Tone> = {
  upload: "neutral",
  checking: "info",
  checklist: "neutral",
  again: "warning",
  results: "info",
  qualified: "success",
  disqualified: "danger",
  clarification_requested: "warning",
  shortfall: "warning",
  withdrawn: "neutral",
};

function stateOf(status: string, evaluation: BidEvaluation | undefined, documents: DocumentWithAi[]): BidState {
  if (status === "withdrawn") return "withdrawn";
  if (status === "shortfall") return "shortfall"; // waiting for the bidder's remaining documents
  if (documents.length === 0) return "upload";
  if (documents.some(documentIsPending)) return "checking";
  const verified = status !== "submitted";
  if (!evaluation || evaluation.results.length === 0 || evaluation.verification_dirty) return verified ? "again" : "checklist";
  if (status === "qualified" || status === "disqualified" || status === "clarification_requested") return status;
  return "results";
}

/** The tender's bidders, where each one stands, and one button to add the next. */
export async function Bidders({
  tender,
  locale,
  canAdd,
  adding,
  officer,
}: {
  tender: TenderView;
  locale: Locale;
  canAdd: boolean;
  adding: boolean;
  /** The signed-in tender officer (or admin), who may make the evaluation report; else null. */
  officer: { fullName: string } | null;
}) {
  const [dict, bids, documents, evaluation] = await Promise.all([
    getDictionary(),
    listBids(tender.id),
    listDocuments(tender.id),
    getTenderEvaluation(tender.id),
  ]);
  const f = dict.flow;
  const base = `/${locale}/officer/tenders/${tender.id}`;
  const evaluations = new Map(evaluation.bids.map((b) => [b.bid_id, b]));

  return (
    <>
      <TenderHeader
        tender={tender}
        locale={locale}
        active="bidders"
        showEvaluation={false}
        labels={{ back: dict.nav.tenders, status: dict.tenderStatus[tender.status], tabs: dict.tabs }}
        actions={
          canAdd && !adding && (
            <Button asChild size="lg">
              <Link href={`${base}?view=add`}>
                <UserPlus className="size-5" aria-hidden />
                {f.addBidder}
              </Link>
            </Button>
          )
        }
      />
      <div className="space-y-6">
        {adding && canAdd && (
          <Card className="max-w-2xl">
            <CardHeader>
              <CardTitle>{f.addBidder}</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <AddBidForm locale={locale} tenderId={tender.id} labels={{
                ...dict.tenderDetail, officialBidId: f.officialBidId, compulsory: f.compulsory, addBidButton: f.continueUpload,
              }} />
              <Link href={base} className="inline-block text-sm text-muted-foreground underline">{dict.common.cancel}</Link>
            </CardContent>
          </Card>
        )}
        {bids.length === 0 ? (
          !adding && <p className="text-muted-foreground">{canAdd ? f.noBidders : dict.tenderDetail.noBids}</p>
        ) : (
          <BidderList
            order={Object.keys(toneOf)}
            labels={{ ...dict.bidderFilters, states: f.bidState, remove: f.removeBidder }}
            fields={{ locale, tender_id: tender.id }}
            errors={dict.actionErrors}
            rows={bids.map((bid) => {
              const state = stateOf(bid.status, evaluations.get(bid.id), documents.filter((doc) => doc.bid_id === bid.id));
              return {
                id: bid.id,
                href: `${base}/bids/${bid.id}`,
                company: bid.company,
                officialBidId: bid.officialBidId ?? null,
                state,
                stateLabel: f.bidState[state],
                tone: toneOf[state],
                // Not once the result is final (the backend refuses it too)
                removeConfirm: canAdd && (OPEN_BID as string[]).includes(bid.status) ? fill(f.removeBidderConfirm, { company: bid.company }) : null,
              };
            })}
          />
        )}
        {officer && bids.length > 0 && (
          <ReportCard
            tenderId={tender.id}
            // Draft unless every bidder (withdrawn ones aside) has a final result
            draft={bids.some((b) => !["qualified", "disqualified", "withdrawn"].includes(b.status))}
            preparedBy={officer.fullName}
            labels={dict.evalReport}
          />
        )}
      </div>
    </>
  );
}
