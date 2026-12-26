import Link from "next/link";
import { notFound } from "next/navigation";

import { ActionButton } from "@/components/action-button";
import { initialsOf } from "@/components/register";
import { TenderHeader } from "@/components/tender-header";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getCurrentUser } from "@/lib/auth";
import { getTender } from "@/lib/data";
import { runEvaluation } from "@/lib/evaluation-actions";
import { getChecklist, getTenderEvaluation, listCriteria, type BidEvaluation, type CriterionResult } from "@/lib/evaluation-api";
import { fill } from "@/lib/format";
import { cn } from "@/lib/utils";

export async function generateMetadata() {
  return { title: (await getDictionary()).matrix.title };
}

type Look = "green" | "amber" | "teal" | "red";
const tile: Record<Look, string> = {
  green: "border-[#a8d5b9] bg-[#e6f4ec] text-[#155c33]",
  amber: "border-[#ebcb8b] bg-[#fff3dc] text-[#7a4d00]",
  teal: "border-[#a9cbc7] bg-[#e6efeb] text-[#1f4f4b]",
  red: "border-[#edb4b0] bg-[#fbe9e8] text-[#9a1f18]",
};
const words: Record<Look, string> = { green: "text-[#155c33]", amber: "text-[#7a4d00]", teal: "text-[#1f4f4b]", red: "text-[#9a1f18]" };

/** One answer: filled once the officer has decided it, in a dashed frame while it is a suggestion. */
function cell(result: CriterionResult | undefined): { sign: string; look: string } {
  if (!result) return { sign: "○", look: "text-[#64625d]" };
  const decided = result.officer_status !== null && !result.system_changed_since_decision;
  switch (result.final_status) {
    case "NOT_MET":
      return { sign: "✕", look: decided ? "bg-[#fbe9e8] text-[#9a1f18]" : "text-[#9a1f18] outline outline-dashed outline-[#b3261e] -outline-offset-4" };
    case "UNCLEAR":
      return { sign: "!", look: decided ? "bg-[#fff3dc] text-[#7a4d00]" : "text-[#7a4d00] outline outline-dashed outline-[#a86a00] -outline-offset-4" };
    default:
      return { sign: "✓", look: decided ? "bg-[#e6f4ec] text-[#155c33]" : "text-[#155c33] outline outline-dashed outline-[#5e9690] -outline-offset-4" };
  }
}

/** Every bidder against every item of the checklist. */
export default async function EvaluationPage({ params }: PageProps<"/[lang]/officer/tenders/[id]/evaluation">) {
  const { id } = await params;
  const [dict, locale, tender, user] = await Promise.all([getDictionary(), getLocale(), getTender(id), getCurrentUser()]);
  if (!tender) notFound();
  const [evaluation, criteria, checklist] = await Promise.all([getTenderEvaluation(id), listCriteria(id), getChecklist(id)]);
  const m = dict.matrix;
  const base = `/${locale}/officer`;
  const bids = evaluation.bids.filter((bid) => bid.bid_status !== "withdrawn");
  const isFinal = (bid: BidEvaluation) => (bid.bid_status === "qualified" || bid.bid_status === "disqualified") && !bid.verification_dirty;
  const finals = bids.filter(isFinal).length;
  const allFinal = bids.length > 0 && finals === bids.length;

  // A column is headed by the item's code and a short word for what is checked
  const checkOf = new Map([...criteria, ...bids.flatMap((bid) => bid.results)].map((item) => [item.code, item]));
  const short = (code: string) => {
    const check = checkOf.get(code)?.check;
    return check && check in m.short ? m.short[check as keyof typeof m.short] : "";
  };

  const overall = (bid: BidEvaluation): { look: Look; result: string; note: string } => {
    const name = m.overallOf;
    if (isFinal(bid)) return bid.bid_status === "qualified" ? { look: "green", result: name.QUALIFIED, note: m.final } : { look: "red", result: name.DISQUALIFIED, note: m.final };
    if (bid.verification_dirty && bid.bid_status !== "submitted") return { look: "teal", result: name.NOT_EVALUATED, note: m.filesChanged };
    if (bid.bid_status === "shortfall") return { look: "amber", result: name.CLARIFICATION_NEEDED, note: m.shortfallOpen };
    if (bid.results.length === 0) return { look: "teal", result: name.NOT_EVALUATED, note: m.verify };
    const look = bid.suggested === "QUALIFIED" ? "green" : bid.suggested === "DISQUALIFIED" ? "red" : "amber";
    return { look, result: name[bid.suggested], note: m.suggestedOnly };
  };

  return (
    <>
      <TenderHeader tender={tender} locale={locale} active="evaluation" />
      <div className="mt-5 flex flex-col gap-4">
        <div className="flex flex-wrap items-center gap-4">
          <div className="min-w-0 flex-1 basis-[18.75rem]">
            <h2 className="text-[1.125rem] font-bold tracking-normal">{m.title}</h2>
            <p className="mt-1 text-[0.8125rem] text-muted-foreground">{checklist ? fill(m.text, { n: checklist.version }) : m.textNoVersion}</p>
          </div>
          <div className="flex flex-wrap items-center gap-3.5 text-[0.75rem] text-[#4a4844]">
            <span className="flex items-center gap-1.5">
              <span className="size-4 border border-[#a8d5b9] bg-[#e6f4ec]" aria-hidden />
              {m.decided}
            </span>
            <span className="flex items-center gap-1.5">
              <span className="size-4 border border-dashed border-[#5e9690] bg-card" aria-hidden />
              {m.suggested}
            </span>
            {/* Tenders evaluated before checklists existed: all bidders are checked at once */}
            {!checklist && tender.status === "under_evaluation" && (user?.role === "admin" || user?.role === "tender_officer") && (
              <ActionButton action={runEvaluation} fields={{ locale, tender_id: id, mode: "rerun" }} label={m.rerun} errors={dict.actionErrors} look="rg-btn2 rg-small" />
            )}
          </div>
        </div>

        <section aria-label={m.title} className="rg-section">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[62.5rem] border-separate border-spacing-0 overflow-clip [&_tbody_tr:last-child>*]:border-b-0">
              <thead>
                <tr className="[&>th]:border-r [&>th]:border-b [&>th]:border-r-[#e4e2dd] [&>th]:border-b-[#cfe0d9] [&>th]:bg-[#e9f0ed] [&>th]:px-2 [&>th]:py-2.5 [&>th]:text-[0.6875rem] [&>th]:font-bold [&>th]:tracking-[0.03em] [&>th]:text-[#1f4f4b] [&>th]:uppercase">
                  <th scope="col" className="w-[20%] text-left">{m.bidder}</th>
                  {evaluation.criteria.map((code) => (
                    <th key={code} scope="col" title={checkOf.get(code)?.title} className="text-center">
                      {code} {short(code)}
                    </th>
                  ))}
                  <th scope="col" className="w-[24%] text-left">{m.overall}</th>
                </tr>
              </thead>
              <tbody>
                {bids.length === 0 && (
                  <tr>
                    <td colSpan={evaluation.criteria.length + 2} className="px-3 py-2.5 text-[0.8125rem]">
                      {m.none}
                    </td>
                  </tr>
                )}
                {bids.map((bid) => {
                  const o = overall(bid);
                  const stale = bid.verification_dirty && bid.bid_status !== "submitted";
                  const results = new Map(stale ? [] : bid.results.map((result) => [result.code, result]));
                  return (
                    <tr key={bid.bid_id} className="[&>*]:border-r [&>*]:border-b [&>*]:border-[#e4e2dd]">
                      <th scope="row" className="px-3 py-2.5 text-left text-[0.8125rem] font-bold">
                        <span className="flex items-center gap-2.5">
                          <span aria-hidden className={cn("flex size-[1.875rem] flex-none items-center justify-center rounded-[0.5rem] border text-[0.6875rem] font-extrabold", tile[o.look])}>
                            {initialsOf(bid.company)}
                          </span>
                          <Link href={`${base}/tenders/${id}/bids/${bid.bid_id}`} className={isFinal(bid) ? "hover:underline" : "rg-link"}>
                            {bid.company}
                          </Link>
                        </span>
                      </th>
                      {evaluation.criteria.map((code) => {
                        const result = results.get(code);
                        const { sign, look } = cell(result);
                        return (
                          <td key={code} className={cn("px-2 py-2.5 text-center text-[0.75rem] font-bold", look)}>
                            <span aria-hidden>{sign}</span>
                            <span className="sr-only">
                              {result ? { MET: dict.bidders.met, NOT_MET: dict.bidders.notMet, UNCLEAR: dict.bidders.unclear, NOT_APPLICABLE: dict.verification.notApplicable }[result.final_status] : dict.bidders.unchecked}
                            </span>
                          </td>
                        );
                      })}
                      <td className={cn("px-2 py-2.5 text-left text-[0.75rem] font-bold", words[o.look])}>
                        <span className="uppercase">{o.result}</span> · {o.note}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className="border-t px-3.5 py-2.5 text-[0.75rem] text-muted-foreground">{m.key}</div>
        </section>

        <div className="flex flex-wrap items-center gap-3 rounded-[0.375rem] border bg-card px-4 py-3.5">
          <span className="min-w-[16.25rem] flex-1 text-[0.8125rem]">
            <b>{fill(m.finals, { done: finals, n: bids.length })}</b> {allFinal ? m.allFinal : m.opens}
          </span>
          {allFinal ? (
            <Link href={`${base}/evaluations/${id}`} className="rg-btn">
              {m.go}
            </Link>
          ) : (
            <button type="button" disabled className="rg-btn">
              {m.go}
            </button>
          )}
        </div>
      </div>
    </>
  );
}
