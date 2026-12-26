import { notFound } from "next/navigation";

import { BidAction } from "@/components/bid/bid-action";
import { BidHeader } from "@/components/bid/bid-header";
import { DocumentUploader } from "@/components/document-uploader";
import { DecisionForm } from "@/components/evaluation/decision-form";
import { ScrollToHash } from "@/components/scroll-to-hash";
import { ValueList } from "@/components/value-list";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getCurrentUser } from "@/lib/auth";
import { checkTitle } from "@/lib/check-title";
import { acceptAllClear, finalizeBid } from "@/lib/evaluation-actions";
import { OPEN_BID, TECHNICAL_DOC_TYPES, getBidEvaluation, type ResultStatus } from "@/lib/evaluation-api";
import { fill, formatDay } from "@/lib/format";
import { pageLink } from "@/lib/page-link";
import { getTenderById, listBids } from "@/lib/tenders-api";
import { cn } from "@/lib/utils";

const COLOUR: Record<ResultStatus, string> = { MET: "rg-green", NOT_MET: "rg-red", UNCLEAR: "rg-amber", NOT_APPLICABLE: "rg-grey" };
const OVERALL = { QUALIFIED: "rg-green", DISQUALIFIED: "bd-out", CLARIFICATION_NEEDED: "rg-amber", NOT_EVALUATED: "rg-grey" } as const;

/**
 * A bid of a tender whose bids are all evaluated at once, without a confirmed checklist.
 * One bid, criterion by criterion: the system's answer with its reason, the numbers it used
 * and the evidence it read, next to the officer's decision.
 */
export async function LegacyBid({ id, bidId }: { id: string; bidId: string }) {
  const [dict, locale, tender, user, bid, bids] = await Promise.all([
    getDictionary(), getLocale(), getTenderById(id), getCurrentUser(), getBidEvaluation(id, bidId), listBids(id),
  ]);
  const about = bids.find((b) => b.id === bidId);
  if (!tender || !bid || !about) notFound();

  const d = dict.decision;
  const h = dict.bidPage.header;
  const isOfficer = user?.role === "admin" || user?.role === "tender_officer";
  // Decisions are possible only while the tender is under evaluation and the bid is open
  const open = tender.status === "under_evaluation" && OPEN_BID.includes(bid.bid_status);
  const fields = { locale, tender_id: id, bid_id: bid.bid_id };
  const statusLabel: Record<ResultStatus, string> = {
    MET: dict.criterionStatus.met,
    NOT_MET: dict.criterionStatus.not_met,
    UNCLEAR: dict.criterionStatus.unclear,
    NOT_APPLICABLE: dict.verification.notApplicable,
  };
  const answer = (status: ResultStatus) => <span className={cn("rg-tag", COLOUR[status])}>{statusLabel[status]}</span>;
  const clearUndecided = bid.results.filter((r) => r.officer_status === null && r.system_status !== "UNCLEAR").length;
  const codeLinks = (codes: string[]) =>
    codes.length === 0 ? d.none : codes.map((code, i) => <span key={code}>{i > 0 && ", "}<a href={`#${code}`}>{code}</a></span>);

  return (
    <>
      <BidHeader
        dict={dict}
        locale={locale}
        tender={tender}
        bid={about}
        status={bid.bid_status}
        actions={
          open && (
            <>
              {clearUndecided > 0 && <BidAction action={acceptAllClear} fields={fields} label={d.acceptAll} buttonClass="rg-btn2" errors={dict.actionErrors} />}
              {isOfficer && (
                <BidAction action={finalizeBid} fields={fields} label={h.finalise} buttonClass="rg-btn" disabled={bid.undecided.length > 0} title={bid.undecided.length > 0 ? h.decideFirst : undefined}
                  confirm={fill(d.finalizeConfirm, { result: dict.overall[bid.suggested] })} errors={dict.actionErrors} />
              )}
            </>
          )
        }
      />
      <ScrollToHash />
      <div className="bd bd-page">
        {!open && <p className="bd-warn" role="status">{tender.status === "under_evaluation" ? d.closed : dict.liveEval.lockedNote}</p>}
        {open && !isOfficer && <p className="bd-evaluators">{d.evaluatorNote}</p>}

        <section className="rg-section overflow-x-auto" aria-label={dict.liveEval.suggested}>
          <table className="rg-table bd-table">
            <thead>
              <tr>{[dict.liveEval.suggested, d.failing, d.unclear, d.undecided].map((name) => <th key={name} scope="col">{name}</th>)}</tr>
            </thead>
            <tbody>
              <tr>
                <td><span className={cn("bd-overall", OVERALL[bid.suggested])}>{dict.overall[bid.suggested]}</span></td>
                <td>{codeLinks(bid.failing)}</td>
                <td>{codeLinks(bid.unclear)}</td>
                <td>{codeLinks(bid.undecided)}</td>
              </tr>
            </tbody>
          </table>
        </section>

        {isOfficer && bid.bid_status !== "withdrawn" && (
          <section className="rg-section" aria-labelledby="more-files">
            <div className="rg-head"><h2 id="more-files">{dict.flow.uploadTitle}</h2></div>
            <div className="px-4 py-3">
              <DocumentUploader tenderId={id} bidId={bidId} labels={dict.upload}
                docTypes={TECHNICAL_DOC_TYPES.map((type) => ({ value: type, label: dict.docTypes[type] }))} />
            </div>
          </section>
        )}

        {bid.results.map((r) => (
          <section key={r.criterion_id} id={r.code} aria-labelledby={`${r.code}-title`} className="rg-section scroll-mt-4 target:border-[#2c6e68]">
            <div className="rg-head">
              <h2 id={`${r.code}-title`}>{r.code} · {checkTitle(r, dict.flow.checkNames, locale)}</h2>
              {answer(r.final_status)}
            </div>
            {r.system_changed_since_decision && <p className="bd-warn rounded-none">{d.changedWarning}</p>}
            <div className="overflow-x-auto">
              <table className="rg-table bd-table">
                <thead>
                  <tr><th scope="col" className="w-1/2">{d.system}</th><th scope="col">{d.officerBy}</th></tr>
                </thead>
                <tbody>
                  <tr>
                    <td>{answer(r.system_status)} {r.system_reason}</td>
                    <td>
                      {r.officer_status ? answer(r.officer_status) : <span className="bd-muted">{d.notDecided}</span>}{" "}
                      {r.officer_note && <span className="whitespace-pre-line">{r.officer_note}</span>}
                      {r.decided_at && <span className="bd-muted block text-[0.75rem]">{fill(d.decidedOn, { date: formatDay(r.decided_at) })}</span>}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            {Object.keys(r.details).length > 0 && (
              <details className="border-t border-[#e4e2dd] px-4 py-2.5" open={r.final_status !== "MET"}>
                <summary className="bd-over cursor-pointer">{d.details}</summary>
                <div className="mt-2"><ValueList values={r.details} locale={locale} names={dict.valueNames} compact /></div>
              </details>
            )}
            <div className="overflow-x-auto border-t border-[#e4e2dd]">
              <table className="rg-table bd-table">
                <thead>
                  <tr><th scope="col" className="w-1/3">{d.evidence}</th><th scope="col">{dict.common.page}</th><th scope="col">{dict.common.item}</th><th scope="col">{dict.common.confidence}</th></tr>
                </thead>
                <tbody>
                  {r.evidence.length === 0 && <tr><td colSpan={4} className="bd-muted">{d.noEvidence}</td></tr>}
                  {r.evidence.map((ev, i) => (
                    <tr key={`${ev.document_id}-${ev.field}-${i}`}>
                      <td><a href={pageLink(locale, id, ev, [ev.quote])} target="_blank" rel="noopener">{ev.filename}</a></td>
                      <td>{ev.page ?? "–"}</td>
                      <td>
                        {dict.fieldNames[ev.field as keyof typeof dict.fieldNames] ?? ev.field}
                        {ev.quote && <span className="bd-muted block whitespace-pre-line">“{ev.quote}”</span>}
                      </td>
                      <td>{ev.confidence === null ? "–" : `${Math.round(ev.confidence * 100)}%`}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {open && (
              <div className="border-t border-[#e4e2dd] px-4 py-3">
                <DecisionForm
                  fields={{ ...fields, criterion_id: r.criterion_id }}
                  systemStatus={r.system_status}
                  officerStatus={r.officer_status}
                  officerNote={r.officer_note}
                  labels={{ ...d, cancel: dict.common.cancel }}
                  statusLabels={statusLabel}
                  errors={dict.actionErrors}
                />
              </div>
            )}
          </section>
        ))}
      </div>
    </>
  );
}
