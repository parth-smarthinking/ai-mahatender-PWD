"use client";

import { useActionState, useState } from "react";

import { Refused, type ActionErrors } from "@/components/bid/bid-action";
import { BidIcon } from "@/components/bid/icons";
import { PassAll } from "@/components/bid/pass-all";
import { SidePage } from "@/components/bid/side-page";
import { QuestionForm } from "@/components/verification/question-form";
import type { Dictionary } from "@/i18n/dictionaries";
import { decideCriterion, type ActionState } from "@/lib/evaluation-actions";
import type { Question } from "@/lib/evaluation-api";
import { fill } from "@/lib/format";
import { pageLink } from "@/lib/page-link";
import { cn } from "@/lib/utils";

type Status = "MET" | "NOT_MET" | "UNCLEAR" | "NOT_APPLICABLE";
export type Area = "legal" | "work" | "finance" | "resources";
const AREAS: Area[] = ["legal", "work", "finance", "resources"];

export interface Place {
  document_id: string;
  page: number | null;
  pages?: number; // of the file, if known
  label: string; // "file.pdf · Page 12"
  to?: number; // its last page, if it has several
  name?: string; // what was checked there: "Valid up to"
  value?: string; // what was read: "28 Nov 2029"
  doubtful?: boolean; // not read surely enough to use: the officer has to look
  words?: string[]; // the words it was read from, marked in yellow
  values?: string[]; // the value itself, marked stronger
}

/** One condition of a rule, checked by itself. `ok` null: the officer has to look. */
export interface Condition {
  name: string; // "Amount"
  ok: boolean | null;
  found?: string;
  needed?: string;
}

export interface BoardItem {
  id: string;
  area: Area;
  mandatory: boolean;
  title: string;
  reason: string;
  system: Status;
  final: Status;
  decided: boolean; // by the officer, and nothing changed since
  changed: boolean; // the system's answer changed after the decision
  note: string | null;
  byAi: boolean; // passed only because the AI found it
  places: Place[]; // the bidder's pages
  possible: boolean; // only places to look, found by kind of document: no proof
  tender: Place | null; // the tender page that asks for it
  questions: Question[];
  conditions: Condition[]; // empty if the rule has none to show
  version: string; // a new one gives fresh forms
}

export interface BoardTexts {
  t: Dictionary["bidPage"]["results"];
  b: Dictionary["flow"]["board"];
  viewer: Dictionary["flow"]["viewer"];
  statuses: Record<Status, string>;
  questions: React.ComponentProps<typeof QuestionForm>["labels"];
  note: string;
  tooShort: string;
}

const fine = (s: Status) => s === "MET" || s === "NOT_APPLICABLE";
// An answer given before the system's changed is an old one: the system's counts until the officer
// looks again. It never turns an officer's "no" into a pass by itself.
const now = (i: BoardItem): Status => (!i.changed ? i.final : fine(i.system) && !fine(i.final) ? "UNCLEAR" : i.system);
const waits = (i: BoardItem) => !i.decided && (!fine(i.system) || i.changed);

const LOOK = {
  MET: { icon: "pass", colour: "text-[#155c33]", tag: "bd-tagPass", sign: "✓" },
  NOT_MET: { icon: "fail", colour: "text-[#9a1f18]", tag: "bd-tagFail", sign: "✕" },
  UNCLEAR: { icon: "review", colour: "text-[#7a4d00]", tag: "bd-tagReview", sign: "!" },
  NOT_APPLICABLE: { icon: "none", colour: "text-[#64625d]", tag: "bd-tagNone", sign: "–" },
} as const;

function areaStatus(items: BoardItem[]): Status {
  const needed = items.filter((i) => i.mandatory);
  if (needed.some((i) => now(i) === "NOT_MET")) return "NOT_MET";
  if (needed.some((i) => now(i) === "UNCLEAR")) return "UNCLEAR";
  return needed.length > 0 && needed.every((i) => now(i) === "NOT_APPLICABLE") ? "NOT_APPLICABLE" : "MET";
}

/**
 * The officer's desk: four major checks, the few items that need a decision, and the document
 * open beside them on the page that matters.
 */
export function ResultsBoard({
  items,
  fields,
  canDecide,
  texts,
  errors,
}: {
  items: BoardItem[];
  fields: Record<string, string>;
  canDecide: boolean;
  texts: BoardTexts;
  errors: ActionErrors;
}) {
  const { t, b, viewer, statuses } = texts;
  const href = (p: Place) => pageLink(fields.locale, fields.tender_id, p, p.words, p.values);
  const left = (a: Area) => items.filter((i) => i.area === a && waits(i)).length;
  // One area at a time: every requirement is in exactly one, so nothing is listed twice.
  const [chosen, setArea] = useState<Area | null>(null);
  const area = chosen ?? AREAS.find((a) => left(a) > 0) ?? AREAS.find((a) => items.some((i) => i.area === a)) ?? "legal";
  const nextArea = AREAS.find((a) => a !== area && left(a) > 0);
  const [picked, setPicked] = useState<string | null>(null);
  const [place, setPlace] = useState<{ item: string; index: number } | null>(null); // -1: the tender page

  const shown = items.filter((i) => i.area === area);
  const todo = shown.filter(waits);
  const passed = shown.filter((i) => !i.decided && fine(i.system) && !i.changed);
  const decided = shown.filter((i) => i.decided);
  // After a decision the item leaves the list and the next one opens by itself.
  const current = shown.find((i) => i.id === picked) ?? todo[0] ?? null;
  const index = place && place.item === current?.id ? place.index : 0;
  const view = current ? (index === -1 ? current.tender : (current.places[index] ?? current.tender)) : null;

  const row = (item: BoardItem) => (
    <Row
      key={item.id}
      item={item}
      open={item.id === current?.id}
      index={index}
      fields={fields}
      canDecide={canDecide}
      texts={texts}
      errors={errors}
      onOpen={() => { setArea(area); setPicked(item.id); setPlace({ item: item.id, index: 0 }); }}
      onPlace={(n) => { setArea(area); setPicked(item.id); setPlace({ item: item.id, index: n }); }}
      onDecided={() => { setArea(area); setPicked(null); }}
    />
  );

  return (
    <>
      <div className="bd-areas" role="group" aria-label={b.all}>
        {AREAS.map((a) => {
          const own = items.filter((i) => i.area === a);
          const n = (s: Status) => own.filter((i) => now(i) === s).length;
          const status = areaStatus(own);
          const asked = own.filter((i) => i.decided && i.final === "UNCLEAR").length; // answered: "Ask bidder"
          const review = n("UNCLEAR") - asked;
          const waiting = own.filter((i) => !i.decided);
          const doubtful = waiting.filter((i) => i.system === "UNCLEAR");
          const counts = [
            n("NOT_MET") > 0 && fill(b.failed, { n: n("NOT_MET") }),
            review > 0 && fill(t.inReview, { n: review }),
            asked > 0 && fill(b.asked, { n: asked }),
            n("MET") > 0 && fill(b.ok, { n: n("MET") }),
            n("NOT_APPLICABLE") > 0 && fill(t.notApplicable, { n: n("NOT_APPLICABLE") }),
          ].filter(Boolean).join(" · ");
          return (
            <div key={a} className="bd-area" data-current={area === a}>
              <button suppressHydrationWarning type="button" aria-pressed={area === a} disabled={own.length === 0} onClick={() => { setArea(a); setPicked(null); }}>
                <b>{b.areas[a]}</b>
                {own.length > 0 && (
                  <span className={cn("bd-result", LOOK[status].tag)}>
                    <span aria-hidden>{LOOK[status].sign}</span> {status === "UNCLEAR" && review === 0 ? b.ask : statuses[status]}
                  </span>
                )}
              </button>
              <span className="bd-counts">
                {own.length === 0 ? t.noItems : counts}
                {canDecide && doubtful.length > 0 && waiting.length > 1 && !waiting.some((i) => i.system === "NOT_MET") && (
                  <>
                    {" · "}
                    <PassAll key={waiting.map((i) => i.id).join()} fields={fields} texts={t} board={b} errors={errors}
                      clear={waiting.filter((i) => i.system === "MET").map((i) => i.id)}
                      doubtful={waiting.filter((i) => i.system !== "MET").map((i) => ({ id: i.id, title: i.title }))} />
                  </>
                )}
              </span>
            </div>
          );
        })}
      </div>

      <div className="bd-desk">
        <div className="flex min-w-0 flex-col gap-4">
          <section aria-live="polite" className="flex flex-col gap-2">
            <h3 className="text-[1rem] font-bold">{b.areas[area]} · {fill(b.todo, { n: todo.length })}</h3>
            {todo.length > 0 ? (
              <>
                <p className="bd-hint">{b.todoHint}</p>
                <ol className="mt-1 flex flex-col gap-2">{todo.map(row)}</ol>
              </>
            ) : (
              <p className="bd-hint">
                {b.todoDone}{" "}
                {nextArea && (
                  <button type="button" className="rg-link font-semibold" onClick={() => { setArea(nextArea); setPicked(null); }}>
                    {b.areas[nextArea]} ({left(nextArea)}) ›
                  </button>
                )}
              </p>
            )}
          </section>
          <Group title={fill(b.passed, { n: passed.length })} open={passed.some((i) => i.id === current?.id)}
            count={passed.length > 0 ? fill(b.ok, { n: passed.length }) : undefined} hint={passed.length > 0 ? b.passedHint : undefined}>
            {passed.map(row)}
          </Group>
          <Group title={fill(b.decided, { n: decided.length })} open={decided.some((i) => i.id === current?.id)}>
            {decided.map(row)}
          </Group>
        </div>

        <div className="bd-beside">
          {view ? (
            <SidePage key={`${current?.id} ${index} ${href(view)}`} documentId={view.document_id} page={view.page ?? 1} pages={view.pages}
              title={view === current?.tender ? `${b.tenderPage}: ${view.label}` : view.label} href={href(view)} words={view.words} values={view.values}
              board={b} viewer={viewer} pageOf={t.pageOf} />
          ) : (
            <p className="bd-pagePanel bd-hint">{current ? b.noPages : b.pickOne}</p>
          )}
        </div>
      </div>
    </>
  );
}

/** "Passed (3)": closed until the officer opens it, or one of its lines is the one shown. */
function Group({ title, count, hint, open, children }: { title: string; count?: string; hint?: string; open: boolean; children: React.ReactNode[] }) {
  const [shown, setShown] = useState(false);
  const visible = shown || open;
  return (
    <section className="bd-group">
      <button suppressHydrationWarning type="button" aria-expanded={visible} onClick={() => setShown(!visible)}>
        <BidIcon name="chevron" className={cn(visible && "rotate-90")} />
        {title}
        {count && <span className="text-[0.78125rem] font-normal text-[#155c33]">{count}</span>}
      </button>
      {visible && (
        <div className="mt-1.5">
          {hint && <p className="bd-hint ml-6">{hint}</p>}
          {children.length > 0 && <ol className="mt-2 flex flex-col gap-2">{children}</ol>}
        </div>
      )}
    </section>
  );
}

function Row({
  item, open, index, fields, canDecide, texts, errors, onOpen, onPlace, onDecided,
}: {
  item: BoardItem;
  open: boolean;
  index: number;
  fields: Record<string, string>;
  canDecide: boolean;
  texts: BoardTexts;
  errors: ActionErrors;
  onOpen: () => void;
  onPlace: (n: number) => void;
  onDecided: () => void;
}) {
  const { t, b, statuses } = texts;
  const status = now(item);
  const look = LOOK[status];
  const checked = item.places.some((p) => p.name); // else only pages to look at
  const answers = { MET: b.pass, NOT_MET: b.fail, UNCLEAR: b.ask, NOT_APPLICABLE: b.notApplicable };
  const answer = item.decided ? fill(b.yourAnswer, { answer: answers[item.final] }) : null;
  return (
    <li className="bd-item" data-open={open}>
      <button suppressHydrationWarning type="button" aria-expanded={open} onClick={onOpen} className="bd-itemHead">
        <BidIcon name={look.icon} size={18} className={cn("mt-px", look.colour)} />
        <span className="min-w-0 flex-1">
          <b className={open ? "font-bold" : "font-semibold"}>{item.title}</b>
          {item.changed && <span className="mt-0.5 block text-[0.75rem] text-[#7a4d00]">{t.changed}</span>}
          {answer && <span className={cn("mt-0.5 block text-[0.75rem]", LOOK[item.final].colour)}>{answer}</span>}
        </span>
        {!item.mandatory && <span className="bd-result bd-tagNone">{b.optional}</span>}
        {item.byAi && <span className="bd-result bd-tagNone">{b.byAi}</span>}
        <span className={cn("bd-result", look.tag)}>{item.decided && item.final === "UNCLEAR" ? b.ask : statuses[status]}</span>
      </button>
      {open && (
        <div className="bd-itemBody">
          <p className="leading-[1.55] break-words">{item.reason}</p>
          {item.changed && <p className="text-[0.75rem] text-[#7a4d00]">{fill(b.earlierAnswer, { answer: answers[item.final] })}</p>}
          {item.note && <p className="text-[0.75rem] whitespace-pre-line text-[#64625d]">{texts.note}: {item.note}</p>}
          {item.conditions.length > 0 && (
            <div className="flex flex-col gap-1.5">
              <span className="bd-over">{b.conditions}</span>
              <ul className="bd-conditions">
                {item.conditions.map((c) => {
                  const one: Status = c.ok === null ? "UNCLEAR" : c.ok ? "MET" : "NOT_MET";
                  return (
                    <li key={c.name}>
                      <BidIcon name={LOOK[one].icon} label={statuses[one]} className={cn("mt-px", LOOK[one].colour)} />
                      <span>
                        <b className="font-semibold">{c.name}</b>
                        {c.found && <span className="block text-[0.75rem] text-[#64625d]">{b.found}: {c.found} · {b.needed}: {c.needed}</span>}
                      </span>
                    </li>
                  );
                })}
              </ul>
            </div>
          )}
          {(item.places.length > 0 || item.tender) && (
            <div className="flex flex-col gap-1.5">
              {item.places.length > 0 && <span className="bd-over">{item.possible ? b.possible : b.checked}</span>}
              {item.places.map((p, i) => (
                <button key={i} type="button" aria-pressed={index === i} title={p.label} onClick={() => onPlace(i)} className="bd-place">
                  <span className="min-w-0 flex-1">
                    <span className="block text-[0.75rem] text-[#64625d]">
                      {p.name ?? p.label}
                      {p.doubtful && <> <span className="bd-result bd-tagReview ml-1">{p.value ? b.doubtful : b.notRead}</span></>}
                    </span>
                    {p.value && <span className="mt-[3px] line-clamp-4 font-semibold break-words"><mark>{p.value}</mark></span>}
                  </span>
                  <span className="shrink-0 text-[0.78125rem] text-[#2c6e68] underline">
                    {p.page && p.to && p.to > p.page ? fill(b.bidderPages, { from: p.page, to: p.to }) : fill(b.bidderPage, { n: p.page ?? 1 })}
                  </span>
                </button>
              ))}
              {item.places.length === 0 && <span className="text-[0.75rem] text-[#64625d]">{b.noPages}</span>}
              {item.tender && (
                <button type="button" aria-pressed={index === -1} title={item.tender.label} onClick={() => onPlace(-1)} className="rg-link self-start text-[0.78125rem] font-semibold">
                  {b.tenderPage}
                </button>
              )}
            </div>
          )}
          {!checked && item.places.length === 0 && !item.tender && <p className="text-[0.75rem] text-[#64625d]">{b.noPages}</p>}
          {canDecide && item.questions.length > 0 && !item.decided && (
            <QuestionForm key={item.version} fields={fields} questions={item.questions} labels={texts.questions} errors={errors} />
          )}
          {canDecide && <Decide key={`${item.version}-${item.decided}`} item={item} fields={fields} texts={texts} errors={errors} onDecided={onDecided} />}
        </div>
      )}
    </li>
  );
}

/** Pass / Fail / Ask bidder / Not applicable, the system's own answer first. A reason is asked
 *  only for another answer. */
function Decide({
  item, fields, texts, errors, onDecided,
}: {
  item: BoardItem;
  fields: Record<string, string>;
  texts: BoardTexts;
  errors: ActionErrors;
  onDecided: () => void;
}) {
  const { t, b } = texts;
  const [choice, setChoice] = useState<Status | null>(null);
  const [editing, setEditing] = useState(!item.decided);
  const [state, action, pending] = useActionState(async (prev: ActionState, form: FormData) => {
    const result = await decideCriterion(prev, form);
    if (result.ok) onDecided();
    return result;
  }, {});
  if (!editing) {
    return <button type="button" className="rg-btn2 bd-decide self-start" onClick={() => setEditing(true)}>{b.changeAnswer}</button>;
  }
  const page = item.possible ? null : item.places[0]?.page;
  // The system asked the officer, so "I looked at this page" is the reason. Editable.
  const suggested = item.system === "UNCLEAR" && page ? fill(b.checkedPage, { n: page }) : "";
  const options: { status: Status; label: string; icon: React.ReactNode }[] = [
    { status: "MET", label: b.pass, icon: <BidIcon name="tick" size={15} stroke={2.4} /> },
    { status: "NOT_MET", label: b.fail, icon: <BidIcon name="cross" size={15} stroke={2.4} /> },
    { status: "UNCLEAR", label: b.ask, icon: <BidIcon name="talk" size={15} /> },
    { status: "NOT_APPLICABLE", label: b.notApplicable, icon: <BidIcon name="dash" size={15} stroke={2.4} /> },
  ];
  options.sort((x, y) => Number(y.status === item.system) - Number(x.status === item.system));
  const hidden = Object.entries({ ...fields, criterion_id: item.id }).map(([name, value]) => (
    <input key={name} type="hidden" name={name} value={value} />
  ));
  return (
    <>
      <div className="flex flex-wrap gap-2 pt-0.5">
        {options.map((o) =>
          o.status === item.system ? (
            <form key={o.status} action={action}>
              {hidden}
              <input type="hidden" name="status" value={o.status} />
              <button type="submit" disabled={pending} aria-busy={pending} className="rg-btn bd-decide">{o.icon}{o.label}</button>
            </form>
          ) : (
            <button key={o.status} type="button" aria-pressed={choice === o.status} disabled={pending} onClick={() => setChoice(o.status)}
              className={cn(choice === o.status ? "rg-btn3" : "rg-btn2", "bd-decide")}>
              {o.icon}{o.label}
            </button>
          ),
        )}
      </div>
      {choice === null && <span className="text-[0.75rem] text-[#64625d]">{t.otherAnswer}</span>}
      {choice !== null && (
        <form action={action} className="flex flex-col gap-2">
          {hidden}
          <input type="hidden" name="status" value={choice} />
          <label className="rg-field" data-plain="true">
            {b.reasonLabel}
            <textarea name="note" required minLength={10} maxLength={4000} title={texts.tooShort} placeholder={b.reasonHint} rows={2} className="rg-input"
              defaultValue={state.error ? state.values?.note : suggested} />
          </label>
          <div className="flex gap-2">
            <button type="submit" disabled={pending} aria-busy={pending} className="rg-btn bd-decide">{b.save}</button>
            <button type="button" disabled={pending} className="rg-btn2 bd-decide" onClick={() => setChoice(null)}>{b.cancel}</button>
          </div>
        </form>
      )}
      <Refused state={state} errors={errors} />
    </>
  );
}
