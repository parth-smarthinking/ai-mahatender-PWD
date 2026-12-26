"use client";

import Link from "next/link";
import { useActionState, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { rich } from "@/components/paper";
import type { Dictionary } from "@/i18n/dictionaries";
import { correctValue } from "@/lib/bid-actions";
import { fill } from "@/lib/format";
import { cn } from "@/lib/utils";

import { Refused, type ActionErrors } from "./bid-action";
import { PageSheet, type PageMark } from "./page-sheet";
import { useMarks } from "./use-marks";

export interface ReadValue {
  name: string; // the field, as in the backend's highlights
  label: string;
  value: string | null; // null: the AI could not read it
  figures: boolean; // an amount
  page: number;
  quote: string | null; // the words it was read from
  sure: string | null; // "Confidence 0.52 · read twice", if the AI was not sure
  note?: string; // corrected, and what was read before
  // Not readable: may an officer type it? `field`: the backend's name for it; null: it takes no
  // correction for this value
  correct?: { field: string | null; type: "text" | "date" | "number" };
}

/**
 * One document: its pages, the words that were read marked in yellow, and beside them what was
 * read. A click on a value shows its page.
 */
export function DocViewer({
  documentId,
  filename,
  info,
  back,
  pages,
  total,
  firstPage,
  type,
  values,
  matched,
  boxes,
  fields,
  texts: t,
  board: b,
  viewer: v,
  errors,
}: {
  documentId: string;
  filename: string;
  info: string; // "CA turnover certificate · Firm · 3 pages · Scanned"
  back: { href: string; label: string };
  pages: number[]; // of this document
  total: number; // of the file it is in
  firstPage: number;
  type: ReactNode; // the list of types
  values?: ReadValue[]; // what the AI read; none: only words to show
  matched?: { words: string[]; values: string[] }; // on the first page
  boxes?: PageMark["boxes"]; // a place on the first page: a signature
  fields: Record<string, string>;
  texts: Dictionary["bidPage"]["viewer"];
  board: Dictionary["flow"]["board"];
  viewer: Dictionary["flow"]["viewer"];
  errors: ActionErrors;
}) {
  const [shown, setShown] = useState(firstPage);
  const [active, setActive] = useState<string | null>(null);
  const [typed, setTyped] = useState("");
  const [find, setFind] = useState("");
  const [places, setPlaces] = useState<{ name: string; page: number; boxes: PageMark["boxes"] }[] | "failed" | null>(null);

  const hasValues = values !== undefined && values.length > 0;
  useEffect(() => {
    if (!hasValues) return;
    const stop = new AbortController();
    fetch(`/api/documents/${documentId}/highlights`, { cache: "no-store", signal: stop.signal })
      .then(async (res) => {
        if (!res.ok) throw new Error(res.statusText);
        setPlaces(await res.json());
      })
      .catch(() => {
        if (!stop.signal.aborted) setPlaces("failed");
      });
    return () => stop.abort();
  }, [documentId, hasValues]);

  const wanted = useMarks(documentId, firstPage, matched?.words ?? [], matched?.values ?? []);
  // The backend marks values; one that could not be read has only the words around it
  const unread = values?.find((one) => one.value === null && one.quote);
  const doubtful = useMarks(documentId, unread?.page ?? 1, unread?.quote ? [unread.quote] : []);
  const search = useMemo(() => (find ? [find] : []), [find]);
  const found = useMarks(documentId, shown, search);
  const read = Array.isArray(places) ? places : [];
  const marks: PageMark[] = [
    ...read.filter((p) => values?.some((x) => x.name === p.name)).map((p) => ({ id: p.name, page: p.page, boxes: p.boxes, active: p.name === active })),
    ...doubtful.marks.map((m) => ({ ...m, id: `unread ${m.id}`, active: unread?.name === active, unsure: true })),
    ...wanted.marks,
    ...(boxes ? [{ id: "box", page: firstPage, boxes, active: true }] : []),
    ...found.marks.map((m) => ({ ...m, id: `find ${m.id}` })),
  ];
  // The list of pages follows the page shown, without moving the window
  const strip = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const list = strip.current;
    const one = list?.querySelector<HTMLElement>("[aria-current]");
    if (!list || !one) return;
    const [at, from] = [one.getBoundingClientRect(), list.getBoundingClientRect()];
    list.scrollBy({ top: at.top - from.top - from.height / 3, left: at.left - from.left - from.width / 3 });
  }, [shown]);
  const go = (page: number) => { setShown(page); setActive(null); };
  const says = find && found.state === "missing" ? t.notOnPage
    : places === "failed" || wanted.state === "failed" ? v.unavailable
    : wanted.state === "missing" && shown === firstPage ? fill(v.notMarked, { n: firstPage })
    : wanted.state === "onlyWords" && shown === firstPage ? fill(v.onlyWords, { n: firstPage }) : null;

  return (
    <div className="bd bd-viewer rg-wide">
      <div className="bd-viewerHead">
        <Link href={back.href} className="rg-link text-[0.8125rem] font-semibold">‹ {back.label}</Link>
        <span aria-hidden className="text-[#bdbab3]">|</span>
        <h1 className="min-w-0 text-[0.875rem] font-bold break-words">{filename}</h1>
        <span className="text-[0.75rem] text-[#64625d]">{info}</span>
        <div className="ml-auto flex flex-wrap items-center gap-1.5">
          <button type="button" aria-label={b.previous} disabled={shown <= 1} onClick={() => go(shown - 1)} className="bd-round">‹</button>
          <span aria-live="polite" className="text-[0.8125rem]">{rich(t.pageOf, { n: <b className="font-bold">{shown}</b>, total })}</span>
          <button type="button" aria-label={b.next} disabled={shown >= total} onClick={() => go(shown + 1)} className="bd-round">›</button>
          <form onSubmit={(e) => { e.preventDefault(); setFind(typed.trim()); }}>
            <input value={typed} maxLength={200} aria-label={t.findLabel} placeholder={t.find} onChange={(e) => { setTyped(e.target.value); if (!e.target.value) setFind(""); }} className="bd-find" />
          </form>
          <a href={`/api/documents/${documentId}/download`} className="rg-btn2 bd-low bd-download">{t.download}</a>
        </div>
        {says && <p role="status" className="basis-full text-right text-[0.75rem] text-[#7a4d00]">{says}</p>}
      </div>

      <div className="bd-viewerDesk">
        <nav aria-label={t.pages} className="bd-thumbs">
          <div ref={strip}>
            {pages.map((n) => (
              <button key={n} type="button" aria-label={fill(b.bidderPage, { n })} aria-current={n === shown ? "page" : undefined} onClick={() => go(n)}>{n}</button>
            ))}
          </div>
        </nav>
        <section aria-label={fill(b.bidderPage, { n: shown })} className="bd-paperDesk">
          <PageSheet documentId={documentId} page={shown} marks={marks} label={fill(b.bidderPage, { n: shown })} failedText={b.pageFailed} loadingText={v.opening} className="bd-paper" />
        </section>
        <aside className="bd-readings">
          {type}
          {matched && matched.words.length + matched.values.length > 0 && (
            <>
              <h2 className="rg-h2 mt-1">{v.lookingFor}</h2>
              <div className="bd-values">
                {(matched.words.length > 0 ? matched.words : matched.values).map((text, i) => <div key={i} className="bd-value"><b className="break-words">{text}</b></div>)}
              </div>
            </>
          )}
          {values && (
            <>
              <h2 className="rg-h2 mt-1">{t.values}</h2>
              <div className="bd-values">
                {values.length === 0 && <div className="bd-value"><span>{v.nothing}</span></div>}
                {values.map((one) => (
                  <Value key={`${one.name} ${one.value} ${one.note}`} one={one} active={one.name === active} fields={fields} texts={t} errors={errors}
                    onShow={() => { setShown(one.page); setActive(one.name); }} />
                ))}
              </div>
            </>
          )}
          <p className="text-[0.75rem] leading-[1.5] text-[#64625d]">{values ? t.recorded : t.viewed}</p>
        </aside>
      </div>
    </div>
  );
}

function Value({ one, active, fields, texts: t, errors, onShow }: {
  one: ReadValue;
  active: boolean;
  fields: Record<string, string>;
  texts: Dictionary["bidPage"]["viewer"];
  errors: ActionErrors;
  onShow: () => void;
}) {
  const [state, action, pending] = useActionState(correctValue, {});
  const { correct } = one;
  return (
    <div className="bd-value" data-unsure={correct !== undefined} data-active={active}>
      <button type="button" aria-pressed={active} onClick={onShow}>
        <span>{one.label} · {fill(t.page, { n: one.page })}</span>
        {one.value === null ? <b className="text-[#7a4d00]">{t.notReadable}</b> : <b className={cn("break-words", one.figures && "bd-mono")}>{one.value}</b>}
        {one.sure && <span className="text-[#7a4d00]">{one.sure}</span>}
        {one.note && <span>{one.note}</span>}
      </button>
      {correct && (
        <form action={action} className="flex flex-col gap-1.5">
          {Object.entries({ ...fields, field: correct.field ?? "" }).map(([name, value]) => <input key={name} type="hidden" name={name} value={value} />)}
          <label className="flex flex-col gap-1 text-[0.6875rem] font-bold text-[#3a3935]">
            {t.correct}
            <input name="value" type={correct.type} required maxLength={300} min={correct.type === "number" ? 0 : undefined} step={correct.type === "number" ? "0.01" : undefined}
              disabled={correct.field === null} placeholder={correct.field === null ? t.cannotCorrect : fill(t.typeIt, { name: one.label })} defaultValue={state.values?.value} className="bd-small" />
          </label>
          <button type="submit" disabled={correct.field === null || pending} aria-busy={pending} className="rg-btn bd-saveValue">{t.save}</button>
          <Refused state={state} errors={errors} />
        </form>
      )}
    </div>
  );
}
