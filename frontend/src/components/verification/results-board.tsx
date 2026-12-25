"use client";

import {
  AlertCircle, Check, ChevronDown, ChevronLeft, ChevronRight, CircleAlert, CircleCheck, CircleMinus, CircleX, ExternalLink, FileText,
  Loader2, MessageCircleQuestion, Minus, Sparkles, X,
} from "lucide-react";
import { useActionState, useState } from "react";

import { Pill, ResultBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { MarkedPage, type MarkLabels } from "@/components/verification/marked-page";
import { PassAll } from "@/components/verification/pass-all";
import { QuestionForm } from "@/components/verification/question-form";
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
  conditions: Condition[]; // empty if the rule has only one
  version: string; // a new one gives fresh forms
}

type Labels = Record<
  | "conditions" | "found" | "needed" | "todo" | "todoHint" | "todoDone" | "passed" | "passedHint" | "decided" | "all" | "byAi" | "larger" | "smaller" | "pageFailed" | "tenderPage" | "bidderPage"
  | "previous" | "next" | "newTab" | "pickOne" | "noPages" | "pass" | "fail" | "ask" | "notApplicable" | "reasonLabel" | "reasonHint" | "save" | "passAll" | "passAllTitle" | "passAllReview" | "passAllClear" | "passAllFailed"
  | "cancel" | "checkedPage" | "changeAnswer" | "possible" | "bidderPages" | "checked" | "doubtful" | "notRead" | "changed" | "note" | "yourAnswer" | "earlierAnswer" | "asked" | "optional" | "ok" | "failed" | "notNeeded" | "notNeededTitle" | "notNeededHint" | "review" | "tooShort",
  string
>;

const fine = (s: Status) => s === "MET" || s === "NOT_APPLICABLE";
// An answer given before the system's changed is an old one: the system's counts until the officer
// looks again. It never turns an officer's "no" into a pass by itself.
const now = (i: BoardItem): Status => (!i.changed ? i.final : fine(i.system) && !fine(i.final) ? "UNCLEAR" : i.system);

function areaStatus(items: BoardItem[]): Status {
  const needed = items.filter((i) => i.mandatory);
  if (needed.some((i) => now(i) === "NOT_MET")) return "NOT_MET";
  if (needed.some((i) => now(i) === "UNCLEAR")) return "UNCLEAR";
  return needed.length > 0 && needed.every((i) => now(i) === "NOT_APPLICABLE") ? "NOT_APPLICABLE" : "MET";
}

/** How many of these fail, need a look, pass or do not apply: every item is in exactly one. */
function Counts({ items, labels }: { items: BoardItem[]; labels: Labels }) {
  const n = (s: Status) => items.filter((i) => now(i) === s).length;
  const asked = items.filter((i) => i.decided && i.final === "UNCLEAR").length; // answered: "Ask bidder"
  const parts = [
    { n: n("NOT_MET"), text: labels.failed, colour: "font-semibold text-danger" },
    { n: n("UNCLEAR") - asked, text: labels.review, colour: "text-warning" },
    { n: asked, text: labels.asked, colour: "text-warning" },
    { n: n("MET"), text: labels.ok, colour: "text-success" },
    { n: n("NOT_APPLICABLE"), text: labels.notNeeded, colour: "text-info" },
  ];
  return (
    <span className="flex flex-wrap gap-x-3 text-sm font-normal">
      {parts.filter((p) => p.n > 0).map((p) => <span key={p.text} className={p.colour}>{fill(p.text, { n: p.n })}</span>)}
    </span>
  );
}

/**
 * The officer's desk: four major checks, the few items that need a decision, and the document
 * open beside them on the page that matters.
 */
export function ResultsBoard({
  items,
  fields,
  canDecide,
  labels,
  markLabels,
  areaLabels,
  statusLabels,
  questionLabels,
  errors,
}: {
  items: BoardItem[];
  fields: Record<string, string>;
  canDecide: boolean;
  labels: Labels;
  markLabels: MarkLabels;
  areaLabels: Record<Area, string>;
  statusLabels: Record<Status, string>;
  questionLabels: React.ComponentProps<typeof QuestionForm>["labels"];
  errors: Record<NonNullable<ActionState["error"]>, string>;
}) {
  const href = (p: Place) => pageLink(fields.locale, fields.tender_id, p, p.words, p.values);
  const open = (i: BoardItem) => !i.decided && (!fine(i.system) || i.changed);
  const left = (a: Area) => items.filter((i) => i.area === a && open(i)).length;
  // One area at a time: every requirement is in exactly one, so nothing is listed twice.
  const [chosen, setArea] = useState<Area | null>(null);
  const area = chosen ?? AREAS.find((a) => left(a) > 0) ?? AREAS.find((a) => items.some((i) => i.area === a)) ?? "legal";
  const nextArea = AREAS.find((a) => a !== area && left(a) > 0);
  const [picked, setPicked] = useState<string | null>(null);
  const [place, setPlace] = useState<{ item: string; index: number } | null>(null); // -1: the tender page

  const shown = items.filter((i) => i.area === area);
  const todo = shown.filter(open);
  const passed = shown.filter((i) => !open(i) && !i.decided && i.system !== "NOT_APPLICABLE");
  const decided = shown.filter((i) => i.decided && i.final !== "NOT_APPLICABLE");
  // Always in sight, decided or not: hidden among the others it could not be found.
  const notNeeded = shown.filter((i) => !open(i) && now(i) === "NOT_APPLICABLE");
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
      labels={labels}
      statusLabels={statusLabels}
      questionLabels={questionLabels}
      errors={errors}
      onOpen={() => { setArea(area); setPicked(item.id); setPlace({ item: item.id, index: 0 }); }}
      onPlace={(n) => { setArea(area); setPicked(item.id); setPlace({ item: item.id, index: n }); }}
      onDecided={() => { setArea(area); setPicked(null); }}
    />
  );

  return (
    <div className="space-y-6">
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4" role="group" aria-label={labels.all}>
        {AREAS.map((a) => {
          const own = items.filter((i) => i.area === a);
          const status = areaStatus(own);
          const review = own.filter((i) => now(i) === "UNCLEAR" && !i.decided).length;
          // "Pass all": what is not decided yet, but never a fail
          const undecided = own.filter((i) => !i.decided);
          const doubtful = undecided.filter((i) => i.system !== "NOT_MET" && open(i));
          const clear = undecided.filter((i) => !open(i));
          return (
            <div key={a}
              className={cn(
                "flex flex-col rounded-2xl border-2",
                status === "NOT_MET" ? "border-danger bg-danger-soft" : status === "UNCLEAR" ? "border-warning/50 bg-card" : "border-success/50 bg-card",
                area === a && "ring-2 ring-foreground ring-offset-2", // open: black, so it is not taken for a red "fail"
              )}>
              <button suppressHydrationWarning type="button" aria-pressed={area === a} disabled={own.length === 0}
                onClick={() => { setArea(a); setPicked(null); }}
                className="flex flex-1 flex-col items-start gap-2 rounded-2xl p-4 text-left transition-colors hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none disabled:opacity-50">
                <span className="block text-base font-semibold">{areaLabels[a]}</span>
                {own.length > 0 && <ResultBadge status={status} label={status === "UNCLEAR" && review === 0 ? labels.ask : statusLabels[status]} />}
                <Counts items={own} labels={labels} />
              </button>
              {canDecide && doubtful.length + clear.length > 0 && (
                <div className="px-4 pb-4">
                  <PassAll area={areaLabels[a]} review={doubtful} clear={clear.map((i) => i.id)}
                    failed={undecided.filter((i) => i.system === "NOT_MET").length} fields={fields} labels={labels} errors={errors} />
                </div>
              )}
            </div>
          );
        })}
      </div>
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <div className="min-w-0 space-y-6">
          <section className="space-y-3" aria-live="polite">
            <h2 className="text-lg font-semibold">{areaLabels[area]} · {fill(labels.todo, { n: todo.length })}</h2>
            {todo.length === 0 ? (
              <>
                <p className="flex items-center gap-2 text-success"><CircleCheck className="size-5" aria-hidden />{labels.todoDone}</p>
                {nextArea && (
                  <Button type="button" variant="outline" onClick={() => { setArea(nextArea); setPicked(null); }}>
                    {areaLabels[nextArea]} ({left(nextArea)})<ChevronRight className="size-4" aria-hidden />
                  </Button>
                )}
              </>
            ) : (
              <>
                <p className="text-sm text-muted-foreground">{labels.todoHint}</p>
                <ol className="space-y-2">{todo.map(row)}</ol>
              </>
            )}
          </section>
          {notNeeded.length > 0 && (
            <section className="space-y-2">
              <h3 className="flex items-center gap-2 text-lg font-semibold text-info">
                <CircleMinus className="size-5" aria-hidden />{fill(labels.notNeededTitle, { n: notNeeded.length })}
              </h3>
              <p className="text-sm text-muted-foreground">{labels.notNeededHint}</p>
              <ol className="space-y-2">{notNeeded.map(row)}</ol>
            </section>
          )}
          {passed.length > 0 && (
            <Group title={fill(labels.passed, { n: passed.length })} counts={<Counts items={passed} labels={labels} />} hint={labels.passedHint} open={passed.some((i) => i.id === current?.id)}>
              {passed.map(row)}
            </Group>
          )}
          {decided.length > 0 && (
            <Group title={fill(labels.decided, { n: decided.length })} counts={<Counts items={decided} labels={labels} />} open={decided.some((i) => i.id === current?.id)}>
              {decided.map(row)}
            </Group>
          )}
        </div>

        <div className="min-w-0 lg:sticky lg:top-4">
          {view ? (
            <div className="space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <FileText className="size-5 shrink-0 text-muted-foreground" aria-hidden />
                <p className="min-w-0 flex-1 truncate font-medium" title={view.label}>
                  {view === current?.tender ? `${labels.tenderPage}: ` : ""}{view.label}
                </p>
                <a href={href(view)} target="_blank" rel="noopener" className="inline-flex items-center gap-1 text-sm text-primary underline">
                  <ExternalLink className="size-4" aria-hidden />{labels.newTab}
                </a>
              </div>
              {index >= 0 && current?.places.length === 0 && <p className="text-sm text-muted-foreground">{labels.noPages}</p>}
              <MarkedPage key={`${current?.id} ${index} ${href(view)}`} documentId={view.document_id} page={view.page ?? 1} words={view.words ?? []} values={view.values} labels={markLabels}
                pageLabels={{ page: labels.bidderPage, previous: labels.previous, next: labels.next, larger: labels.larger, smaller: labels.smaller, failed: labels.pageFailed }} />
            </div>
          ) : (
            <p className="rounded-xl border border-dashed p-8 text-center text-muted-foreground">
              {current ? labels.noPages : labels.pickOne}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}

function Group({ title, counts, hint, open, children }: { title: string; counts: React.ReactNode; hint?: string; open: boolean; children: React.ReactNode }) {
  const [shown, setShown] = useState(false);
  const visible = shown || open;
  return (
    <section className="space-y-2">
      <button suppressHydrationWarning type="button" aria-expanded={visible} onClick={() => setShown(!visible)} className="flex flex-wrap items-center gap-2 text-left text-lg font-semibold">
        <ChevronDown className={cn("size-5 transition-transform", !visible && "-rotate-90")} aria-hidden />{title}{counts}
      </button>
      {hint && <p className="text-sm text-muted-foreground">{hint}</p>}
      {visible && <ol className="space-y-2">{children}</ol>}
    </section>
  );
}

const ICON = { MET: CircleCheck, NOT_MET: CircleX, UNCLEAR: CircleAlert, NOT_APPLICABLE: CircleMinus } as const;
// The whole row in the colour of its answer: red fails, yellow needs the officer, green passes, blue does not apply.
const ROW = {
  MET: "border-success/30 border-l-success bg-success-soft",
  NOT_MET: "border-danger/30 border-l-danger bg-danger-soft",
  UNCLEAR: "border-warning/30 border-l-warning bg-warning-soft",
  NOT_APPLICABLE: "border-info/30 border-l-info bg-info-soft",
} as const;
const COLOUR = { MET: "text-success", NOT_MET: "text-danger", UNCLEAR: "text-warning", NOT_APPLICABLE: "text-info" } as const;

function Row({
  item, open, index, fields, canDecide, labels, statusLabels, questionLabels, errors, onOpen, onPlace, onDecided,
}: {
  item: BoardItem;
  open: boolean;
  index: number;
  fields: Record<string, string>;
  canDecide: boolean;
  labels: Labels;
  statusLabels: Record<Status, string>;
  questionLabels: React.ComponentProps<typeof QuestionForm>["labels"];
  errors: Record<NonNullable<ActionState["error"]>, string>;
  onOpen: () => void;
  onPlace: (n: number) => void;
  onDecided: () => void;
}) {
  const status = now(item);
  const Icon = ICON[status];
  const checked = item.places.some((p) => p.name); // else only pages to look at
  // A decided row shows the officer's answer in the words of the buttons: "Needs review" after
  // "Ask the bidder" read like a rejection.
  const answers = { MET: labels.pass, NOT_MET: labels.fail, UNCLEAR: labels.ask, NOT_APPLICABLE: labels.notApplicable };
  const answer = item.decided ? fill(labels.yourAnswer, { answer: answers[item.final] }) : null;
  const DecidedIcon = answer && item.final === "UNCLEAR" ? MessageCircleQuestion : Icon;
  return (
    <li className={cn("overflow-hidden rounded-xl border border-l-[6px]", ROW[status], item.changed && "ring-1 ring-warning", open && "ring-2 ring-foreground")}>
      <button suppressHydrationWarning type="button" aria-expanded={open} onClick={onOpen} className="flex w-full items-start gap-3 p-3 text-left">
        <DecidedIcon className={cn("mt-0.5 size-5 shrink-0", COLOUR[status])} aria-label={answer ? undefined : statusLabels[status]} aria-hidden={answer ? true : undefined} />
        <span className="min-w-0 flex-1">
          <span className={cn("font-medium", open ? "block" : "line-clamp-2")}>{item.title}</span>
          {answer && <span className={cn("mt-0.5 block text-sm font-medium", COLOUR[item.final])}>{answer}</span>}
        </span>
        <span className="flex shrink-0 flex-col items-end gap-1">
          {(!answer || status === "NOT_APPLICABLE") && <ResultBadge status={status} label={statusLabels[status]} />}
          {!item.mandatory && <Pill tone="neutral" label={labels.optional} />}
        </span>
      </button>
      {open && (
        <div className="space-y-3 border-t bg-card p-3">
          {item.byAi && <Pill tone="info" Icon={Sparkles} label={labels.byAi} />}
          <p className="break-words">{item.reason}</p>
          {item.changed && <p className="text-sm text-warning">{labels.changed} {fill(labels.earlierAnswer, { answer: answers[item.final] })}</p>}
          {item.note && <p className="text-sm whitespace-pre-line text-muted-foreground">{labels.note}: {item.note}</p>}
          {item.conditions.length > 0 && <Conditions items={item.conditions} labels={labels} statusLabels={statusLabels} />}
          {item.possible && <p className="text-sm text-muted-foreground">{labels.possible}</p>}
          {checked && (
            <div className="space-y-1.5">
              <p className="text-sm font-medium text-muted-foreground">{labels.checked}</p>
              <ul className="space-y-1.5">
                {item.places.map((p, i) => (
                  <li key={i}>
                    <button type="button" aria-pressed={index === i} title={p.label} onClick={() => onPlace(i)}
                      className={cn(
                        "flex w-full items-start gap-3 rounded-lg border px-3 py-2 text-left transition-colors hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none",
                        index === i && "border-primary bg-secondary/50",
                      )}>
                      <span className="min-w-0 flex-1">
                        <span className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
                          {p.name}{p.doubtful && <Pill tone="warning" label={p.value ? labels.doubtful : labels.notRead} className="px-2 py-0.5 text-xs" />}
                        </span>
                        {p.value && (
                          <span className="line-clamp-4 font-medium break-words">
                            <mark className={cn("rounded-sm px-1 text-foreground", index === i ? "bg-yellow-300" : "bg-yellow-100")}>{p.value}</mark>
                          </span>
                        )}
                      </span>
                      <span className="shrink-0 text-sm text-primary underline">
                        {p.page && p.to && p.to > p.page ? fill(labels.bidderPages, { from: p.page, to: p.to })
                          : p.page ? fill(labels.bidderPage, { n: p.page }) : <FileText className="size-4" aria-hidden />}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <div className="flex flex-wrap items-center gap-2">
            {!checked && item.places.map((p, i) => (
              <Button key={`${p.document_id}-${p.page}`} type="button" size="sm" variant={index === i ? "default" : "outline"} title={p.label}
                onClick={() => onPlace(i)}>
                {p.page && p.to && p.to > p.page ? fill(labels.bidderPages, { from: p.page, to: p.to }) : p.page ? fill(labels.bidderPage, { n: p.page }) : <FileText className="size-4" aria-hidden />}
              </Button>
            ))}
            {!checked && item.places.length > 1 && (
              <>
                <Button type="button" size="sm" variant="ghost" aria-label={labels.previous} disabled={index <= 0} onClick={() => onPlace(index - 1)}>
                  <ChevronLeft className="size-4" aria-hidden />
                </Button>
                <Button type="button" size="sm" variant="ghost" aria-label={labels.next} disabled={index >= item.places.length - 1} onClick={() => onPlace(index + 1)}>
                  <ChevronRight className="size-4" aria-hidden />
                </Button>
              </>
            )}
            {item.tender && (
              <Button type="button" size="sm" variant={index === -1 || item.places.length === 0 ? "default" : "ghost"} title={item.tender.label} onClick={() => onPlace(-1)}>
                {labels.tenderPage}
              </Button>
            )}
          </div>
          {canDecide && item.questions.length > 0 && !item.decided && (
            <QuestionForm key={item.version} fields={fields} questions={item.questions} labels={questionLabels} errors={errors} />
          )}
          {canDecide && <Decide key={`${item.version}-${item.decided}`} item={item} fields={fields} labels={labels} errors={errors} onDecided={onDecided} />}
        </div>
      )}
    </li>
  );
}

function Conditions({ items, labels, statusLabels }: { items: Condition[]; labels: Labels; statusLabels: Record<Status, string> }) {
  return (
    <div className="space-y-1.5">
      <p className="text-sm font-medium text-muted-foreground">{labels.conditions}</p>
      <ul className="divide-y rounded-lg border">
        {items.map((c) => {
          const status: Status = c.ok === null ? "UNCLEAR" : c.ok ? "MET" : "NOT_MET";
          const Icon = ICON[status];
          return (
            <li key={c.name} className="flex items-start gap-3 px-3 py-2">
              <Icon className={cn("mt-0.5 size-5 shrink-0", COLOUR[status])} aria-label={statusLabels[status]} />
              <span className="min-w-0 flex-1">
                <span className="block font-medium">{c.name}</span>
                {c.found && (
                  <span className="block text-sm text-muted-foreground">
                    {labels.found}: {c.found} · {labels.needed}: {c.needed}
                  </span>
                )}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/** Pass / Fail / Ask bidder. A reason is asked only when it differs from the system's answer. */
function Decide({
  item, fields, labels, errors, onDecided,
}: {
  item: BoardItem;
  fields: Record<string, string>;
  labels: Labels;
  errors: Record<NonNullable<ActionState["error"]>, string>;
  onDecided: () => void;
}) {
  const [choice, setChoice] = useState<Status | null>(null);
  const [editing, setEditing] = useState(!item.decided);
  const [state, action, pending] = useActionState(async (prev: ActionState, form: FormData) => {
    const result = await decideCriterion(prev, form);
    if (result.ok) onDecided();
    return result;
  }, {});
  if (!editing) {
    return <Button type="button" variant="outline" size="sm" onClick={() => setEditing(true)}>{labels.changeAnswer}</Button>;
  }
  const page = item.possible ? null : item.places[0]?.page;
  // The system asked the officer, so "I looked at this page" is the reason. Editable.
  const suggested = item.system === "UNCLEAR" && page ? fill(labels.checkedPage, { n: page }) : "";
  const options: { status: Status; label: string; icon: React.ReactNode }[] = [
    { status: "MET", label: labels.pass, icon: <Check className="size-5" aria-hidden /> },
    { status: "NOT_MET", label: labels.fail, icon: <X className="size-5" aria-hidden /> },
    { status: "UNCLEAR", label: labels.ask, icon: <MessageCircleQuestion className="size-5" aria-hidden /> },
    { status: "NOT_APPLICABLE", label: labels.notApplicable, icon: <Minus className="size-5" aria-hidden /> },
  ];
  const hidden = Object.entries({ ...fields, criterion_id: item.id }).map(([name, value]) => (
    <input key={name} type="hidden" name={name} value={value} />
  ));
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        {options.map((o) =>
          o.status === item.system ? (
            <form key={o.status} action={action}>
              {hidden}
              <input type="hidden" name="status" value={o.status} />
              <Button type="submit" disabled={pending}>
                {pending && choice === null ? <Loader2 className="size-5 animate-spin" aria-hidden /> : o.icon}{o.label}
              </Button>
            </form>
          ) : (
            <Button key={o.status} type="button" variant="outline" aria-pressed={choice === o.status} disabled={pending}
              className={cn(choice === o.status && "border-primary ring-1 ring-primary")} onClick={() => setChoice(o.status)}>
              {o.icon}{o.label}
            </Button>
          ),
        )}
      </div>
      {choice !== null && (
        <form action={action} className="space-y-2">
          {hidden}
          <input type="hidden" name="status" value={choice} />
          <label className="block space-y-1 text-sm">
            <span className="font-medium">{labels.reasonLabel}</span>
            <Textarea name="note" required minLength={10} maxLength={4000} title={labels.tooShort} placeholder={labels.reasonHint}
              defaultValue={state.error ? state.values?.note : suggested} className="min-h-16 text-[15px]" />
          </label>
          <div className="flex gap-2">
            <Button type="submit" disabled={pending}>
              {pending && <Loader2 className="size-5 animate-spin" aria-hidden />}{labels.save}
            </Button>
            <Button type="button" variant="ghost" disabled={pending} onClick={() => setChoice(null)}>{labels.cancel}</Button>
          </div>
        </form>
      )}
      {state.error && (
        <p role="alert" className="flex items-start gap-2 rounded-xl bg-danger-soft p-3 text-sm text-danger">
          <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span>{errors[state.error]}{state.detail && <span className="block font-medium">{state.detail}</span>}</span>
        </p>
      )}
    </div>
  );
}
