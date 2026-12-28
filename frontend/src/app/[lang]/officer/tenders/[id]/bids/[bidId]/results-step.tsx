import Link from "next/link";

import { AiProgress } from "@/components/bid/ai-progress";
import { BidAction } from "@/components/bid/bid-action";
import { BidIcon } from "@/components/bid/icons";
import { ShortfallReplies } from "@/components/shortfall/shortfall-replies";
import { ResultsBoard, type BoardItem, type Condition, type Place } from "@/components/verification/results-board";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries";
import { acceptAllClear, verifyAgain } from "@/lib/evaluation-actions";
import { checkTitle } from "@/lib/check-title";
import { checkedText, wordsOf } from "@/lib/checked-value";
import { OPEN_BID, questionsOf, type BidEvaluation, type BidProgress, type CriterionResult, type ResultStatus } from "@/lib/evaluation-api";
import { fill, formatDay, formatINR } from "@/lib/format";
import { pageLink } from "@/lib/page-link";
import { pageList } from "@/lib/page-list";
import { possiblePages } from "@/lib/possible-pages";
import type { Shortfall } from "@/lib/shortfall-api";
import { listDocuments, type ApiDocument } from "@/lib/tenders-api";
import { cn } from "@/lib/utils";

// What needs the officer comes first
const ORDER: ResultStatus[] = ["NOT_MET", "UNCLEAR", "MET", "NOT_APPLICABLE"];

const OVERALL = { QUALIFIED: "rg-green", DISQUALIFIED: "bd-out", CLARIFICATION_NEEDED: "rg-amber", NOT_EVALUATED: "rg-grey" } as const;
const COUNT = { NOT_MET: "bd-red", UNCLEAR: "bd-amber", MET: "bd-green", NOT_APPLICABLE: "bd-muted font-semibold" } as const;

/** The figures a rule compared, when it does not list its conditions itself. */
function comparedBy(r: CriterionResult, names: Dictionary["bidPage"]["results"]["compared"]): Condition[] {
  const d = r.details;
  const figure = (key: string) => (d[key] !== undefined && d[key] !== null && Number.isFinite(Number(d[key])) ? Number(d[key]) : null);
  const years = d.turnover && typeof d.turnover === "object" ? Object.values(d.turnover).map(Number) : [];
  const amounts: [string, number | null][] = [
    [names.average, figure("average")],
    [names.capacity, figure("bid_capacity")],
    [names.highest, r.check === "maximum_turnover" && years.length > 0 ? Math.max(...years) : null],
  ];
  const needed = figure("required_min");
  const day = (key: string) => (typeof d[key] === "string" && /^\d{4}-\d{2}-\d{2}$/.test(d[key]) ? d[key] : null);
  const [valid, end] = [day("valid_upto"), day("bid_end")];
  return [
    ...amounts.filter((a): a is [string, number] => a[1] !== null && needed !== null)
      .map(([name, found]) => ({ name, ok: found >= (needed ?? 0), found: formatINR(found), needed: formatINR(needed ?? 0) })),
    ...(valid && end ? [{ name: names.valid, ok: valid >= end, found: formatDay(valid), needed: formatDay(end) }] : []),
  ];
}

/** Step 4: the answers, the few open questions, and the officer's decision. */
export async function ResultsStep({
  dict,
  locale,
  fields,
  bid,
  progress,
  canVerify,
  checklistCurrent,
  filesReady,
  checklistHref,
  documents,
  shortfall,
}: {
  dict: Dictionary;
  locale: Locale;
  fields: { locale: string; tender_id: string; bid_id: string };
  bid: BidEvaluation;
  progress: BidProgress;
  canVerify: boolean;
  checklistCurrent: boolean;
  filesReady: boolean;
  checklistHref: string;
  documents: ApiDocument[];
  shortfall: Shortfall | null; // the documents asked for from the bidder
}) {
  const f = dict.flow;
  const v = dict.verification;
  const d = dict.decision;
  const isOpen = OPEN_BID.includes(bid.bid_status);
  const stale = bid.verification_dirty || bid.results.length === 0;
  const ai = bid.ai_check;
  const b = f.board;
  const t = dict.bidPage.results;
  const paper = await listDocuments(fields.tender_id); // the tender's own, for their number of pages
  const canDecide = canVerify && isOpen && !stale && checklistCurrent && !ai?.running;
  const statusLabel: Record<ResultStatus, string> = {
    MET: v.pass,
    NOT_MET: v.fail,
    UNCLEAR: v.needsReview,
    NOT_APPLICABLE: v.notApplicable,
  };
  // An answer given before the system's changed is an old one: count the system's until it is looked
  // at again. It never turns an officer's "no" into a pass by itself (the board has the same rule).
  const fine = (s: ResultStatus) => s === "MET" || s === "NOT_APPLICABLE";
  const now = (r: CriterionResult): ResultStatus =>
    !r.system_changed_since_decision ? r.final_status : fine(r.system_status) && !fine(r.final_status) ? "UNCLEAR" : r.system_status;
  const results = [...bid.results].sort((a, b) => ORDER.indexOf(now(a)) - ORDER.indexOf(now(b)));
  const count = (status: ResultStatus) => results.filter((r) => now(r) === status).length;
  const clearUndecided = results.filter((r) => r.officer_status === null && r.system_status !== "UNCLEAR" && r.system_status !== "NOT_MET").length;
  // A document inside a merged PDF is shown as the PDF it is in: one page is listed once.
  const uploadOf = (id: string) => {
    const doc = documents.find((x) => x.id === id);
    return (doc?.part_of && documents.find((x) => x.id === doc.part_of)) || doc;
  };
  const pagesOf = (id: string) => [...documents, ...paper].find((x) => x.id === id)?.quality.pages;
  const pageLabel = (name: string, page: number | null) => (page ? `${name} · ${fill(d.page, { n: page })}` : name);
  const names: Record<string, string> = { ...v.fields, ...dict.fieldNames };
  const items: BoardItem[] = results.map((r) => {
    // One place for every value that was checked: what it is, what was read, and where.
    const places: Place[] = [];
    const add = (place: Place) => {
      const key = (p: Place) => [p.document_id, p.page, p.name, p.value].join("|");
      if (!places.some((p) => key(p) === key(place))) places.push({ pages: pagesOf(place.document_id), ...place });
    };
    // Values that could not be used come first: they are why the officer has to look.
    for (const q of questionsOf(r)) {
      const source = uploadOf(q.document_id);
      const page = q.page ?? documents.find((x) => x.id === q.document_id)?.page_from ?? null;
      const read = checkedText(q.field, q.value, locale, v);
      const id = source?.id ?? q.document_id;
      if (!read && !q.page && [...places, ...r.evidence].some((p) => p.page === page)) continue; // that page is listed
      add({
        document_id: id,
        page,
        label: pageLabel(source?.original_filename ?? q.filename, page),
        name: names[q.field] ?? q.field,
        value: read ?? undefined,
        doubtful: true,
        words: q.quote ? [q.quote] : [],
        values: wordsOf(q.value),
      });
    }
    for (const ev of r.evidence) {
      const source = uploadOf(ev.document_id);
      const id = source?.id ?? ev.document_id;
      const page = ev.page ?? documents.find((x) => x.id === ev.document_id)?.page_from ?? null;
      if (ev.field === "reviewed_document") {
        // The paper itself was asked for: show where it begins, with its title marked.
        const paper = documents.find((x) => x.id === ev.document_id);
        const title = source?.quality.found_parts?.find((p) => p.page_from === page)?.title;
        const type = paper?.doc_type && dict.docTypes[paper.doc_type as keyof typeof dict.docTypes];
        add({
          document_id: id, page, to: paper?.page_to ?? undefined, label: pageLabel(source?.original_filename ?? ev.filename, page),
          name: b.paper, value: type || title || paper?.original_filename, words: title ? [title] : [],
        });
        continue;
      }
      const byAi = ev.field === "found_by_ai";
      // The AI gives its words once for all its pages: on the others, look for the paper's
      // title and for whatever of those words is there.
      const title = byAi && !ev.quote && source?.quality.found_parts?.find((p) => p.page_from === page)?.title;
      const said = byAi && !ev.quote && r.evidence.find((e) => e.field === "found_by_ai" && e.quote)?.quote;
      add({
        document_id: id,
        page,
        label: pageLabel(source?.original_filename ?? ev.filename, page),
        name: byAi ? b.byAi : (names[ev.field] ?? ev.field),
        value: (byAi ? ev.quote : checkedText(ev.field, ev.value, locale, v)) ?? undefined,
        words: [ev.quote, title, said].filter((text) => typeof text === "string"),
        values: byAi ? [] : wordsOf(ev.value),
      });
    }
    const possible = places.length === 0;
    if (possible) {
      for (const p of possiblePages(r.title, documents)) {
        const label = p.to > p.from ? `${p.filename} · ${fill(f.merged.pages, { from: p.from, to: p.to })}` : pageLabel(p.filename, p.from);
        places.push({ document_id: p.document_id, page: p.from, pages: pagesOf(p.document_id), to: p.to, label });
      }
    }
    return {
      id: r.criterion_id,
      area: r.area,
      mandatory: r.mandatory,
      title: checkTitle(r, f.checkNames, locale),
      reason: r.system_reason,
      system: r.system_status,
      final: r.final_status,
      decided: r.officer_status !== null && !r.system_changed_since_decision,
      changed: r.system_changed_since_decision,
      note: r.officer_note,
      byAi: r.details.found_by_ai === true,
      places,
      possible: possible && places.length > 0,
      tender: r.clause && { document_id: r.clause.document_id, page: r.clause.page, pages: pagesOf(r.clause.document_id), label: pageLabel(r.clause.reference, r.clause.page), words: r.clause_quote ? [r.clause_quote] : [] },
      questions: questionsOf(r),
      conditions: r.details.conditions?.map((c) => ({ ...c, name: (b.conditionNames as Record<string, string>)[c.key] ?? c.key })) ?? comparedBy(r, t.compared),
      version: r.evaluated_at,
    };
  });
  const mustConfirm = !checklistCurrent || bid.results.length === 0;

  return (
    <div className="bd bd-page bd-results">
      {shortfall && (
        <ShortfallReplies fields={fields} shortfall={shortfall} canEdit={canVerify}
          titles={shortfall.missing.map((m) => items.find((i) => i.id === m.criterion_id)?.title ?? m.name)}
          texts={dict.bidPage.shortfall} words={dict.shortfall} upload={dict.upload}
          remove={{ label: f.deleteFile, confirm: f.deleteConfirm }} errors={dict.actionErrors} />
      )}
      {(stale || !checklistCurrent) && (
        <div className="bd-alert">
          <BidIcon name="pencil" />
          <span role="status">{mustConfirm ? f.checklistChanged : filesReady ? f.filesChanged : f.filesNotReady}</span>
          {canVerify && mustConfirm && <Link href={checklistHref}>{f.goChecklist} ›</Link>}
          {canVerify && !mustConfirm && filesReady && (
            <BidAction action={verifyAgain} fields={fields} label={f.verifyAgain} buttonClass="bd-alertButton" errors={dict.actionErrors}>{f.verifyAgain} ›</BidAction>
          )}
        </div>
      )}
      {progress.running && progress.requirements.length > 0 && (
        <AiProgress tenderId={fields.tender_id} bidId={fields.bid_id} first={progress} text={f.live.requirements} />
      )}
      {canVerify && isOpen && !stale && checklistCurrent && bid.bidder_ai && ai && !ai.running && ai.status !== "done" && (
        <div className="bd-alert">
          <BidIcon name="pencil" />
          <span role="status">{ai.status === "failed" ? b.ai.failed : b.ai.notYet}</span>
          <BidAction action={verifyAgain} fields={fields} label={b.ai.start} buttonClass="bd-alertButton" errors={dict.actionErrors}
            confirm={ai.to_read > 0 ? fill(b.ai.confirmRead, { n: ai.to_read }) : b.ai.confirmNotes}>{b.ai.start} ›</BidAction>
        </div>
      )}

      {results.length > 0 && (
        <section aria-labelledby="results-title" className="bd-summary">
          <h2 id="results-title">{isOpen ? f.resultsTitle : f.finalResult}</h2>
          <div className="flex flex-wrap items-center gap-x-[1.125rem] gap-y-2 text-[0.875rem]">
            <span className="bd-muted">{isOpen ? dict.liveEval.suggested : dict.liveEval.final}:</span>
            <span className={cn("bd-overall", OVERALL[bid.suggested])}>{dict.overall[bid.suggested]}</span>
            {ORDER.filter((s) => count(s) > 0).map((s) => <b key={s} className={COUNT[s]}>{count(s)} {statusLabel[s]}</b>)}
          </div>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2.5">
            {canDecide && clearUndecided > 0 && (
              <BidAction action={acceptAllClear} fields={fields} label={fill(f.acceptAll, { n: clearUndecided })} buttonClass="rg-btn2 bd-decide" errors={dict.actionErrors}>
                <BidIcon name="allPassed" />{fill(f.acceptAll, { n: clearUndecided })}
              </BidAction>
            )}
            <span className="bd-muted text-[0.8125rem]">
              {!isOpen ? (stale ? null : d.closed) : bid.undecided.length > 0 ? fill(f.leftToDecide, { n: bid.undecided.length }) : t.allDecided}
            </span>
            <span className="flex-1" />
            {ai?.status === "done" && (
              <span className="bd-hint">
                {fill(b.ai.done, { n: ai.pages })}{" "}
                {ai.unread.length > 0 && fill(b.ai.unread, { list: ai.unread.map((u) => `${u.filename} ${pageList(u.pages)}`).join("; ") })}
              </span>
            )}
          </div>
        </section>
      )}

      {items.length > 0 && (
        <ResultsBoard
          items={items}
          fields={fields}
          canDecide={canDecide}
          texts={{ t, b, viewer: f.viewer, statuses: statusLabel, questions: { ...f.questions, yes: v.yes, no: v.no, fields: v.fields }, note: d.note, tooShort: d.tooShort }}
          errors={dict.actionErrors}
        />
      )}

      {ai?.status === "done" && (
        <details className="bd-group">
          <summary><BidIcon name="chevron" />{b.ai.info}</summary>
          <ul className="bd-information">
            {Object.entries(ai.information).map(([key, a]) => {
              const first = a.answer === "met" ? a.pages[0] : undefined;
              return (
                <li key={key}>
                  {b.ai.infoNames[key as keyof typeof b.ai.infoNames] ?? key}:{" "}
                  {first ? (
                    <a target="_blank" rel="noopener" href={pageLink(locale, fields.tender_id, first, [a.words])}>{b.ai.seen} · {fill(d.page, { n: first.page })}</a>
                  ) : (
                    <span className="bd-muted">{b.ai.notSeen}</span>
                  )}
                </li>
              );
            })}
          </ul>
        </details>
      )}
      {items.length > 0 && <p className="bd-hint">{b.ai.cannot}</p>}
    </div>
  );
}
