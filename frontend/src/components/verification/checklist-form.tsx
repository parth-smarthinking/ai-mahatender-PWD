"use client";

import { startTransition, useActionState, useState, type FormEvent, type ReactNode } from "react";

import { BidAction, Refused, type ActionErrors } from "@/components/bid/bid-action";
import { useConfirm } from "@/components/confirm-dialog";
import { rich } from "@/components/paper";
import type { Dictionary } from "@/i18n/dictionaries";
import { confirmAndVerify, deleteCriterion, verifyAgain } from "@/lib/evaluation-actions";
import { fill, formatINR } from "@/lib/format";
import { cn } from "@/lib/utils";

export interface PlaceLink {
  href: string;
  label: string;
}

export interface ChecklistRow {
  id: string;
  code: string; // "C1"
  title: string;
  limit: string; // "Class A or above"
  figures: boolean; // the limit is an amount
  from: PlaceLink | string; // the page it was read on, or "Template"
  names: string[]; // the values this check has
  params: Record<string, unknown>;
  unclear: boolean; // the tender gives two values, or another one than was entered
  standard: string[]; // values that came from the department's template: to be checked
  choices: { value: number; places: PlaceLink[] }[]; // the tender prints more than one amount
  offer: { values: Record<string, string | number>; place: PlaceLink } | null; // what the tender prints
  notes: { text: string; place: PlaceLink | null }[]; // how a value was calculated or found
}

const PERCENTS = ["one_work_percent", "two_works_percent", "three_works_percent"];
const REQUIRED = [
  "required_amount", "exemption_allowed", "required_class", "similar_work_definition",
  "percent_of_estimated_cost", "turnover_years", "M",
];
const FORM = "checklist-form"; // the table and the button beside it belong to one form

const Open = ({ place }: { place: PlaceLink }) => (
  <a href={place.href} target="_blank" rel="noopener">{place.label}</a>
);

/**
 * The tender's checklist: what is checked, its limit, where that comes from, and what only the
 * officer can fill in. Confirming it verifies the bidder straight away. What the officer types
 * is kept in React state, so nothing is lost when a requirement is added, or when the backend
 * refuses. Unticking a line takes it off the list, for every bidder of the tender.
 */
export function ChecklistForm({
  fields,
  rows,
  closing,
  closingPlace,
  yearlyValue,
  confirmed,
  canEdit,
  aiCompares,
  intro,
  more,
  reader,
  texts: c,
  words: f,
  paramNames,
  errors,
}: {
  fields: Record<string, string>;
  rows: ChecklistRow[];
  closing: string | null;
  closingPlace: (PlaceLink & { value: string }) | null; // where the tender gives the closing
  yearlyValue: number | null; // null: the tender's completion period is not known
  confirmed: { version: number; current: boolean } | null;
  canEdit: boolean;
  aiCompares: boolean; // the AI may read this bidder's files
  intro: ReactNode;
  more: ReactNode; // the requirements the AI found
  reader: ReactNode; // the button that lets the AI read the tender papers
  texts: Dictionary["bidPage"]["checklist"];
  words: Dictionary["flow"]["checklist"];
  paramNames: Record<string, string>;
  errors: ActionErrors;
}) {
  const ask = useConfirm();
  const [typed, setTyped] = useState<Record<string, string>>({});
  const [state, action, pending] = useActionState(confirmAndVerify, {});
  const [removed, remove, removing] = useActionState(deleteCriterion, {});

  const set = (values: Record<string, string>) => setTyped((old) => ({ ...old, ...values }));
  const saved = (row: ChecklistRow, name: string) =>
    row.params[name] === null || row.params[name] === undefined ? "" : String(row.params[name]);
  const valueOf = (row: ChecklistRow, name: string) => typed[`${row.id}:${name}`] ?? saved(row, name);
  // The officer may keep other values on purpose: shown, but it stops nothing
  const offeredBy = (row: ChecklistRow, value: (name: string) => string) =>
    Object.entries(row.offer?.values ?? {}).filter(([name, v]) => (value(name) || (name === "percent_of" ? "estimated_cost" : "")) !== String(v));

  /** The values that have to be filled in: what is saved, or what is typed now. */
  function missing(row: ChecklistRow, value: (name: string) => string): string[] {
    const empty = row.names.filter((n) => REQUIRED.includes(n) && value(n).trim() === "");
    const percents = row.names.filter((n) => PERCENTS.includes(n));
    return percents.length > 0 && percents.every((n) => value(n).trim() === "") ? [...empty, ...percents] : empty;
  }

  /** The values this line asks about, as long as the page is open. */
  function asked(row: ChecklistRow): string[] {
    const standard = row.standard.some((n) => row.names.includes(n)) ? row.standard : row.standard.length > 0 ? row.names : [];
    const names = new Set([
      ...missing(row, (n) => saved(row, n)), ...standard, ...(row.unclear ? row.names : []),
      ...(row.choices.length > 0 ? ["required_amount"] : []), ...offeredBy(row, (n) => saved(row, n)).map(([n]) => n),
    ]);
    return row.names.filter((n) => names.has(n));
  }

  /** What the officer should look at here; it does not stop the confirmation. */
  function doubt(row: ChecklistRow): string | null {
    if (valueOf(row, "percent_of") === "yearly_value" && yearlyValue === null) return f.noPeriod;
    if (Object.keys(typed).some((key) => key.startsWith(`${row.id}:`))) return null; // answered
    if (row.choices.length > 0) return row.choices.length > 1 ? f.twoAmounts : f.otherAmount;
    if (row.unclear) return f.unclear;
    if (row.standard.length === 0 || !canEdit) return null;
    return row.standard.every((name) => name in paramNames)
      ? fill(f.checkThese, { names: row.standard.map((name) => paramNames[name]).join(", ") }) : f.checkThis;
  }

  function input(row: ChecklistRow, name: string): ReactNode {
    const value = valueOf(row, name);
    const id = `p:${row.id}:${name}`;
    const common = {
      id,
      name: id,
      form: FORM,
      value,
      disabled: !canEdit,
      required: REQUIRED.includes(name),
      className: cn("bd-small", missing(row, (n) => saved(row, n)).includes(name) && "bd-needed"),
      onChange: (e: { target: { value: string } }) => set({ [`${row.id}:${name}`]: e.target.value }),
    };
    if (name === "required_class" || name === "exemption_allowed") {
      const options = name === "required_class" ? ["A", "B", "C", "D"].map((v) => [v, v]) : [["yes", f.yes], ["no", f.no]];
      return (
        <select suppressHydrationWarning {...common}>
          <option value="">{f.choose}</option>
          {options.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
        </select>
      );
    }
    if (name === "percent_of") {
      return (
        <select suppressHydrationWarning {...common} value={value || "estimated_cost"}>
          {["estimated_cost", "yearly_value"].map((v) => <option key={v} value={v}>{paramNames[v] ?? v}</option>)}
        </select>
      );
    }
    if (name === "similar_work_definition") return <input {...common} maxLength={2000} placeholder={c.similarHint} />;
    const percent = PERCENTS.includes(name) || name === "percent_of_estimated_cost";
    return <input {...common} type="number" min={0} max={percent ? 100 : undefined} step={name.endsWith("years") ? 1 : "any"} />;
  }

  async function removeRow(row: ChecklistRow) {
    const message = fill(f.removeConfirm, { title: row.title });
    if (!(await ask({ title: f.remove, message, action: f.remove, danger: true }))) return;
    const form = new FormData();
    for (const [name, v] of Object.entries(fields)) form.set(name, v);
    form.set("criterion_id", row.id);
    startTransition(() => remove(form));
  }

  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); // the browser has already checked the required boxes
    const form = new FormData(e.currentTarget);
    startTransition(() => action(form));
  }

  const closes = typed.closing ?? closing ?? "";
  const askClosing = !closing || (closingPlace !== null && closing !== closingPlace.value);
  const waiting = [
    ...(askClosing && !closes ? [c.closing] : []),
    ...rows.filter((row) => missing(row, (n) => valueOf(row, n)).length > 0).map((row) => row.code),
  ];
  const total = rows.length + (askClosing ? 1 : 0);
  // A line is ticked once its values are filled in, so "select all" leads to the first empty one
  const empty = rows.flatMap((row) => missing(row, (n) => valueOf(row, n)).slice(0, 1).map((name) => `p:${row.id}:${name}`));

  return (
    <div className="bd bd-two">
      <div className="bd-main">
        {intro}
        <form id={FORM} onSubmit={submit} className="contents">
          {Object.entries(fields).map(([name, value]) => <input key={name} type="hidden" name={name} value={value} />)}
          {rows.map((row) => <input key={row.id} type="hidden" name="item" value={row.id} />)}
          {!askClosing && <input type="hidden" name="closing" value={closes} />}
        </form>
        <section className="rg-section" aria-label={c.title}>
          <div className="overflow-x-auto">
            <table className="rg-table bd-table bd-checklist">
              <thead>
                <tr>
                  <th scope="col">
                    {c.columns.use}
                    <label className="bd-selectAll">
                      <input suppressHydrationWarning type="checkbox" checked={empty.length === 0} disabled={!canEdit || empty.length === 0}
                        onChange={() => document.getElementById(empty[0])?.focus()} />
                      {c.selectAll}
                    </label>
                  </th>
                  {(["item", "limit", "from", "state"] as const).map((name) => <th key={name} scope="col">{c.columns[name]}</th>)}
                </tr>
              </thead>
              <tbody>
                {askClosing && (
                  <tr className={closes ? undefined : "bd-ask"}>
                    <td />
                    <td><b>{c.closing}</b></td>
                    <td>
                      <input form={FORM} name="closing" type="datetime-local" required disabled={!canEdit} value={closes} aria-label={c.closing}
                        onChange={(e) => set({ closing: e.target.value })} className={cn("bd-small", !closing && "bd-needed")} />
                      {closingPlace && canEdit && closes !== closingPlace.value && (
                        <>
                          <p className="bd-doubt">{f.otherClosing}</p>
                          <button type="button" className="rg-btn2 bd-mini" onClick={() => set({ closing: closingPlace.value })}>{f.useClosing}</button>
                        </>
                      )}
                    </td>
                    <td>{closingPlace ? <Open place={closingPlace} /> : "–"}</td>
                    <td><State problem={!closes} doubt={closingPlace !== null && closes !== closingPlace.value} texts={c} /></td>
                  </tr>
                )}
                {rows.map((row) => {
                  const problem = missing(row, (n) => valueOf(row, n)).length > 0;
                  const names = asked(row);
                  const offered = offeredBy(row, (n) => valueOf(row, n));
                  const look = doubt(row);
                  return (
                    <tr key={row.id} className={problem ? "bd-ask" : undefined}>
                      <td>
                        <input suppressHydrationWarning type="checkbox" checked={!problem} disabled={!canEdit || removing} aria-label={fill(c.use, { code: row.code })}
                          onChange={() => (problem ? document.getElementById(`p:${row.id}:${names[0]}`)?.focus() : removeRow(row))} />
                      </td>
                      <td><b>{row.code}</b> {row.title}</td>
                      <td className={row.figures && names.length === 0 ? "bd-mono" : undefined}>
                        {row.limit && <span className={cn("block", row.figures && "bd-mono")}>{row.limit}</span>}
                        {names.map((name) => (
                          <label key={name} className="bd-asked">
                            {name === "similar_work_definition" ? c.similar : (paramNames[name] ?? name)}
                            {input(row, name)}
                          </label>
                        ))}
                        {look && <p className="bd-doubt">{look}</p>}
                        {row.choices.length > 0 && (
                          <span className="bd-choices">
                            {row.choices.map((choice) => {
                              const chosen = Number(valueOf(row, "required_amount") || NaN) === choice.value;
                              return (
                                <span key={choice.value}>
                                  <button type="button" disabled={!canEdit} aria-pressed={chosen} className={cn(chosen ? "rg-btn3" : "rg-btn2", "bd-mini")}
                                    onClick={() => set({ [`${row.id}:required_amount`]: String(choice.value) })}>
                                    {fill(chosen ? f.used : f.use, { amount: formatINR(choice.value) })}
                                  </button>{" "}
                                  {choice.places.map((place, i) => <span key={place.href}>{i > 0 && " · "}<Open place={place} /></span>)}
                                </span>
                              );
                            })}
                          </span>
                        )}
                        {row.offer && offered.length > 0 && (
                          <>
                            <p className="bd-doubt">
                              {fill(f.otherValues, { values: offered.map(([name, value]) => `${paramNames[name] ?? name}: ${paramNames[value] ?? value}`).join(" · ") })}{" "}
                              <Open place={row.offer.place} />
                            </p>
                            <button type="button" disabled={!canEdit} className="rg-btn2 bd-mini"
                              onClick={() => set(Object.fromEntries(offered.map(([name, value]) => [`${row.id}:${name}`, String(value)])))}>
                              {f.useValues}
                            </button>
                          </>
                        )}
                        {names.length > 0 && row.notes.map((note) => (
                          <p key={note.text} className="bd-remark">{note.text}{note.place && <> <Open place={note.place} /></>}</p>
                        ))}
                      </td>
                      <td>{typeof row.from === "string" ? row.from : <Open place={row.from} />}</td>
                      <td><State problem={problem} doubt={look !== null || offered.length > 0} texts={c} /></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
        <Refused state={removed} errors={errors} />
        {more}
      </div>

      <aside className="bd-side">
        {reader}
        <section className="bd-confirm" aria-labelledby="confirm-title">
          <h2 id="confirm-title" className="rg-h2">{c.confirmTitle}</h2>
          <span>
            {fill(waiting.length > 0 ? c.waiting : c.ready, { n: total - waiting.length, total, codes: waiting.join(", ") })}
          </span>
          <ul>
            <li>{rich(c.savedAs, { version: <b>{fill(c.version, { n: (confirmed?.version ?? 0) + 1 })}</b> })}</li>
            <li>{c.rulesRun}</li>
            <li>{aiCompares ? c.aiCompares : c.aiOff}</li>
          </ul>
          <button type="submit" form={FORM} className="rg-btn" disabled={!canEdit || pending || waiting.length > 0} aria-busy={pending}>
            {pending ? f.confirming : c.confirm}
          </button>
          <Refused state={state} errors={errors} />
          {confirmed?.current && canEdit && (
            <BidAction action={verifyAgain} fields={fields} label={fill(c.verifyWith, { n: confirmed.version })} buttonClass="bd-linkButton" errors={errors} />
          )}
        </section>
        <section className="bd-evaluators">{rich(c.evaluatorNote, { evaluators: <b>{c.evaluators}</b> })}</section>
      </aside>
    </div>
  );
}

function State({ problem, doubt, texts }: { problem: boolean; doubt: boolean; texts: Dictionary["bidPage"]["checklist"] }) {
  if (problem) return <span className="bd-amber font-bold">{texts.states.input}</span>;
  if (doubt) return <span className="bd-amber font-semibold">{texts.states.check}</span>;
  return <span className="bd-green font-semibold">{texts.states.clear}</span>;
}
