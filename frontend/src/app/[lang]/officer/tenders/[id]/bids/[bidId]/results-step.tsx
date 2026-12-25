import { CheckCheck, Flag, PenLine, RefreshCw, Sparkles, TriangleAlert } from "lucide-react";
import Link from "next/link";

import { ActionButton } from "@/components/action-button";
import { ShortfallDialog } from "@/components/shortfall/shortfall-dialog";
import { OverallBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LiveChecklist } from "@/components/verification/live-checklist";
import { ResultsBoard, type BoardItem, type Place } from "@/components/verification/results-board";
import type { Locale } from "@/i18n/config";
import type { getDictionary } from "@/i18n/dictionaries";
import { acceptAllClear, finalizeBid, verifyAgain } from "@/lib/evaluation-actions";
import { checkTitle } from "@/lib/check-title";
import { checkedText, wordsOf } from "@/lib/checked-value";
import { OPEN_BID, questionsOf, type BidEvaluation, type BidProgress, type CriterionResult, type ResultStatus } from "@/lib/evaluation-api";
import { fill } from "@/lib/format";
import { pageLink } from "@/lib/page-link";
import { pageList } from "@/lib/page-list";
import { possiblePages } from "@/lib/possible-pages";
import { getShortfallItems } from "@/lib/shortfall-api";
import type { ApiDocument } from "@/lib/tenders-api";

// What needs the officer comes first
const ORDER: ResultStatus[] = ["NOT_MET", "UNCLEAR", "MET", "NOT_APPLICABLE"];

const COUNT_COLOUR: Record<ResultStatus, string> = {
  NOT_MET: "text-danger", UNCLEAR: "text-warning", MET: "text-success", NOT_APPLICABLE: "text-info",
};

/** Step 3: the answers, the few open questions, and the officer's decision. */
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
  canRaiseShortfall,
  signaturesLeft,
  signaturesHref,
}: {
  dict: Awaited<ReturnType<typeof getDictionary>>;
  locale: Locale;
  fields: { locale: string; tender_id: string; bid_id: string };
  bid: BidEvaluation;
  progress: BidProgress;
  canVerify: boolean;
  checklistCurrent: boolean;
  filesReady: boolean;
  checklistHref: string;
  documents: ApiDocument[];
  canRaiseShortfall: boolean;
  signaturesLeft: number; // signatures no officer has looked at yet
  signaturesHref: string;
}) {
  const f = dict.flow;
  const v = dict.verification;
  const d = dict.decision;
  const isOpen = OPEN_BID.includes(bid.bid_status);
  const stale = bid.verification_dirty || bid.results.length === 0;
  const ai = bid.ai_check;
  const b = f.board;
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
  const pageLabel = (name: string, page: number | null) => (page ? `${name} · ${fill(d.page, { n: page })}` : name);
  const names: Record<string, string> = { ...v.fields, ...dict.fieldNames };
  const items: BoardItem[] = results.map((r) => {
    // One place for every value that was checked: what it is, what was read, and where.
    const places: Place[] = [];
    const add = (place: Place) => {
      const key = (p: Place) => [p.document_id, p.page, p.name, p.value].join("|");
      if (!places.some((p) => key(p) === key(place))) places.push(place);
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
        places.push({ document_id: p.document_id, page: p.from, to: p.to, label });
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
      tender: r.clause && { document_id: r.clause.document_id, page: r.clause.page, label: pageLabel(r.clause.reference, r.clause.page), words: r.clause_quote ? [r.clause_quote] : [] },
      questions: questionsOf(r),
      conditions: (r.details.conditions ?? []).map((c) => ({ ...c, name: (b.conditionNames as Record<string, string>)[c.key] ?? c.key })),
      version: r.evaluated_at,
    };
  });
  const mustConfirm = !checklistCurrent || bid.results.length === 0;
  // Not met or unclear: the likely missing documents, for the shortfall popup
  const suggestions = canRaiseShortfall && results.length > 0 ? await getShortfallItems(fields.tender_id, fields.bid_id) : [];

  return (
    <div className="space-y-6">
      {canRaiseShortfall && results.length > 0 && (
        <div className="flex justify-end">
          <ShortfallDialog key={suggestions.map((s) => `${s.criterion_id} ${s.ticked}`).join()} fields={fields} suggestions={suggestions}
            names={Object.fromEntries(items.map((i) => [i.id, i.title]))}
            labels={{ ...dict.shortfall, cancel: dict.common.cancel }} errors={dict.actionErrors} />
        </div>
      )}
      {(stale || !checklistCurrent) && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-warning-soft p-4">
          <p className="flex items-start gap-2 text-[15px] text-warning">
            <TriangleAlert className="mt-0.5 size-5 shrink-0" aria-hidden />
            {mustConfirm ? f.checklistChanged : filesReady ? f.filesChanged : f.filesNotReady}
          </p>
          {canVerify && mustConfirm && (
            <Button asChild><Link href={checklistHref}>{f.goChecklist}</Link></Button>
          )}
          {canVerify && !mustConfirm && filesReady && (
            <ActionButton action={verifyAgain} fields={fields} label={f.verifyAgain} size="default"
              icon={<RefreshCw className="size-5" aria-hidden />} errors={dict.actionErrors} />
          )}
        </div>
      )}

      {isOpen && signaturesLeft > 0 && results.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-warning-soft p-4">
          <p className="flex items-start gap-2 text-[15px] text-warning">
            <PenLine className="mt-0.5 size-5 shrink-0" aria-hidden />{fill(f.signatures.left, { n: signaturesLeft })}
          </p>
          <Button asChild variant="outline"><Link href={signaturesHref}>{f.signatures.review}</Link></Button>
        </div>
      )}

      <LiveChecklist part="requirements" tenderId={fields.tender_id} bidId={fields.bid_id} first={progress} labels={f.live} docTypes={dict.docTypes} />
      {canVerify && isOpen && !stale && checklistCurrent && bid.bidder_ai && ai && !ai.running && ai.status !== "done" && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-info-soft p-4">
          <p className="text-[15px] text-info">{ai.status === "failed" ? b.ai.failed : b.ai.notYet}</p>
          <ActionButton action={verifyAgain} fields={fields} label={b.ai.start} size="default"
            icon={<Sparkles className="size-5" aria-hidden />} errors={dict.actionErrors}
            confirm={ai.to_read > 0 ? fill(b.ai.confirmRead, { n: ai.to_read }) : b.ai.confirmNotes} />
        </div>
      )}

      {results.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>{isOpen ? f.resultsTitle : f.finalResult}</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex flex-wrap items-center gap-3">
              {isOpen && <span className="text-sm text-muted-foreground">{dict.liveEval.suggested}:</span>}
              <OverallBadge status={bid.suggested} label={dict.overall[bid.suggested]} />
              {/* "0 Fail" is shown too: nothing there would leave the officer guessing */}
              {ORDER.filter((s) => count(s) > 0 || s === "NOT_MET").map((s) => (
                <span key={s} className={`text-base font-semibold ${count(s) > 0 ? COUNT_COLOUR[s] : "text-muted-foreground"}`}>{count(s)} {statusLabel[s]}</span>
              ))}
            </div>
            {canDecide && (
              <div className="flex flex-wrap items-start gap-3">
                {clearUndecided > 0 && (
                  <ActionButton action={acceptAllClear} fields={fields} label={fill(f.acceptAll, { n: clearUndecided })}
                    icon={<CheckCheck className="size-5" aria-hidden />} variant="outline" errors={dict.actionErrors} />
                )}
                {bid.undecided.length === 0 ? (
                  <ActionButton action={finalizeBid} fields={fields} label={d.finalize} icon={<Flag className="size-5" aria-hidden />}
                    confirm={[signaturesLeft > 0 && fill(f.signatures.finalWarning, { n: signaturesLeft }), fill(d.finalizeConfirm, { result: dict.overall[bid.suggested] })].filter(Boolean).join(" ")} errors={dict.actionErrors} />
                ) : (
                  <p className="self-center text-sm text-muted-foreground">{fill(f.leftToDecide, { n: bid.undecided.length })}</p>
                )}
              </div>
            )}
            {locale === "mr" && <p className="text-sm text-muted-foreground">{d.englishNote}</p>}
          </CardContent>
        </Card>
      )}

      {ai?.status === "done" && (
        <div className="space-y-1 text-sm text-muted-foreground">
          <p>{fill(b.ai.done, { n: ai.pages })}</p>
          {ai.unread.length > 0 && (
            <p className="text-warning">
              {fill(b.ai.unread, { list: ai.unread.map((u) => `${u.filename} ${pageList(u.pages)}`).join("; ") })}
            </p>
          )}
        </div>
      )}

      {items.length > 0 && (
        <ResultsBoard
          items={items}
          fields={fields}
          canDecide={canDecide}
          labels={{ ...b, note: d.note, changed: d.changedWarning, tooShort: d.tooShort }}
          markLabels={f.viewer}
          areaLabels={b.areas}
          statusLabels={statusLabel}
          questionLabels={{ ...f.questions, yes: v.yes, no: v.no, fields: v.fields }}
          errors={dict.actionErrors}
        />
      )}

      {ai?.status === "done" && (
        <details className="rounded-2xl border p-4">
          <summary className="cursor-pointer font-medium">{b.ai.info}</summary>
          <ul className="mt-3 space-y-2 text-[15px]">
            {Object.entries(ai.information).map(([key, a]) => {
              const first = a.answer === "met" ? a.pages[0] : undefined;
              return (
                <li key={key}>
                  {b.ai.infoNames[key as keyof typeof b.ai.infoNames] ?? key}:{" "}
                  {first ? (
                    <a className="text-primary underline" target="_blank" rel="noopener"
                      href={pageLink(locale, fields.tender_id, first, [a.words])}>
                      {b.ai.seen} · {fill(d.page, { n: first.page })}
                    </a>
                  ) : (
                    <span className="text-muted-foreground">{b.ai.notSeen}</span>
                  )}
                </li>
              );
            })}
          </ul>
        </details>
      )}
      {items.length > 0 && <p className="text-sm text-muted-foreground">{b.ai.cannot}</p>}
      {!isOpen && !stale && checklistCurrent && <p className="text-sm text-muted-foreground">{d.closed}</p>}
    </div>
  );
}
