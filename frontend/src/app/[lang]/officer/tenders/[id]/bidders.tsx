import { TenderHeader } from "@/components/tender-header";
import { AddBidder } from "@/components/tenders/add-bidder";
import { BidderList, type BidderRow, type CheckMark } from "@/components/tenders/bidder-list";
import type { Locale } from "@/i18n/config";
import { getDictionary, type Dictionary } from "@/i18n/dictionaries";
import { getTenderEvaluation, type BidEvaluation } from "@/lib/evaluation-api";
import { fill } from "@/lib/format";
import { documentIsPending, listBids, listDocuments, type BidView, type DocumentWithAi, type TenderView } from "@/lib/tenders-api";

const markOf = { MET: "met", NOT_MET: "notMet", UNCLEAR: "unclear", NOT_APPLICABLE: "met" } as const;

/** What one line says about a bidder: the checks so far, the step in hand, and what comes next. */
function rowOf(bid: BidView, evaluation: BidEvaluation | undefined, documents: DocumentWithAi[], codes: string[], href: string, b: Dictionary["bidders"]): BidderRow {
  const results = new Map(evaluation?.results.map((result) => [result.code, result]));
  const final = bid.status === "qualified" || bid.status === "disqualified";
  const again = bid.status !== "submitted" && bid.status !== "withdrawn" && (results.size === 0 || (evaluation?.verification_dirty ?? false));
  const checked = results.size > 0 && !again;
  const marks: CheckMark[] = codes.map((code) => (checked && results.has(code) ? markOf[results.get(code)!.final_status] : "unchecked"));
  const count = (mark: CheckMark) => marks.filter((m) => m === mark).length;
  const uploads = documents.filter((doc) => !doc.part_of);

  let text = b.unchecked;
  if (again) text = b.waiting;
  else if (checked && bid.status === "disqualified") text = fill(b.mandatoryNotMet, { n: evaluation?.failing.length ?? 0 });
  else if (checked && count("met") === codes.length) text = fill(b.allMet, { met: codes.length, n: codes.length });
  else if (checked) {
    text = [
      [b.nMet, count("met")],
      [b.nNotMet, count("notMet")],
      [b.nUnclear, count("unclear")],
    ].flatMap(([words, n]) => (n ? [fill(String(words), { n: Number(n) })] : [])).join(" · ");
  }

  const at = (step: number, name: string) => ({ step, stepText: fill(b.stepNow, { n: step, name }) });
  const place = bid.status === "withdrawn" ? { step: 0, stepText: b.state.withdrawn }
    : again ? at(1, b.filesChanged)
    : final ? { step: 5, stepText: b.allDone }
    : checked ? at(4, b.steps.results)
    : uploads.length === 0 ? at(1, b.steps.upload)
    : documents.some(documentIsPending) ? at(1, b.filesRead)
    : at(2, b.steps.checklist);

  return {
    id: bid.id,
    href,
    name: bid.company,
    bidId: bid.officialBidId,
    files: uploads.map((doc) => doc.original_filename),
    marks,
    checked: text,
    ...place,
    state: again || bid.status === "submitted" ? "under_evaluation" : (bid.status as BidderRow["state"]),
    action: bid.status === "withdrawn" ? "open" : again || final ? null : "continue",
  };
}

/** The tender's bidders, where each one stands, and a row to add the next. */
export async function Bidders({ tender, locale, canAdd, active }: { tender: TenderView; locale: Locale; canAdd: boolean; active: "overview" | "bidders" }) {
  const [dict, bids, documents, evaluation] = await Promise.all([
    getDictionary(),
    listBids(tender.id),
    listDocuments(tender.id),
    getTenderEvaluation(tender.id),
  ]);
  const b = dict.bidders;
  const codes = evaluation.criteria;
  const evaluations = new Map(evaluation.bids.map((bid) => [bid.bid_id, bid]));
  return (
    <>
      <TenderHeader tender={tender} locale={locale} active={active} />
      <section aria-label={dict.common.bidder} className="rg-section mt-5">
        <BidderList
          dict={b}
          locale={locale}
          tenderId={tender.id}
          canDelete={canAdd}
          errors={dict.actionErrors}
          range={codes.length > 1 ? `${codes[0]}–${codes[codes.length - 1]}` : (codes[0] ?? "")}
          rows={bids.map((bid) =>
            rowOf(bid, evaluations.get(bid.id), documents.filter((doc) => doc.bid_id === bid.id), codes, `/${locale}/officer/tenders/${tender.id}/bids/${bid.id}`, b),
          )}
        />
        {canAdd && <AddBidder locale={locale} tenderId={tender.id} labels={b} errors={dict.tenderDetail.bidErrors} />}
      </section>
    </>
  );
}
