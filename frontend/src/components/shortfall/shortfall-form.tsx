"use client";

import { useActionState, useEffect, useState, useTransition } from "react";

import { Refused, type ActionErrors } from "@/components/bid/bid-action";
import { rich } from "@/components/paper";
import type { Dictionary } from "@/i18n/dictionaries";
import { fill } from "@/lib/format";
import { previewLetter, raiseShortfall } from "@/lib/shortfall-actions";
import type { LetterText } from "@/lib/shortfall-api";

import { LetterFiles } from "./letter-files";
import { LetterPaper } from "./letter-paper";

export interface AskRow {
  id: string; // the requirement, or the file that can't be opened
  criterion_id: string | null;
  name: string; // goes to the bidder: always English
  title: string; // the same in the officer's language
  reason: string; // the bidder reads this
  from: string; // "From result C3 · Not verified"
  ticked: boolean;
}

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

/** A day in India, as the date field writes it (YYYY-MM-DD): today, or `ahead` days later. */
function indianDay(ahead: number): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(new Date(Date.now() + ahead * 86_400_000));
}

/**
 * Asking the bidder for documents: what is ticked and how it is sent on the left, the letter
 * on the right. The requirements that are not met or unclear come ticked, with a reason the
 * officer can edit; others are added by name.
 */
export function ShortfallForm({
  fields,
  rows,
  canEdit,
  texts: t,
  words: s,
  errors,
}: {
  fields: { locale: string; tender_id: string; bid_id: string };
  rows: AskRow[];
  canEdit: boolean;
  texts: Dictionary["bidPage"]["shortfall"];
  words: Dictionary["shortfall"];
  errors: ActionErrors;
}) {
  const [chosen, setChosen] = useState<Set<string>>(() => new Set(rows.filter((r) => r.ticked).map((r) => r.id)));
  const [reasons, setReasons] = useState<Record<string, string>>({}); // only the edited ones
  const [others, setOthers] = useState<string[]>([]);
  const [typed, setTyped] = useState("");
  const [byEmail, setByEmail] = useState(true);
  const [email, setEmail] = useState("");
  const [replyBy, setReplyBy] = useState("");
  const [[earliest, latest]] = useState(() => [indianDay(0), indianDay(365)]); // the API allows the same
  const [problem, setProblem] = useState<string | null>(null);
  const [letter, setLetter] = useState<LetterText | null>(null);
  const [, startPreview] = useTransition();
  const [state, formAction, pending] = useActionState(raiseShortfall, {});

  const all: AskRow[] = [
    ...rows,
    ...others.map((name) => ({ id: `other:${name}`, criterion_id: null, name, title: name, reason: "", from: t.addedByYou, ticked: true })),
  ];
  const missing = all.filter((r) => chosen.has(r.id))
    .map((r) => ({ name: r.name, reason: (reasons[r.id] ?? r.reason).trim().slice(0, 600), criterion_id: r.criterion_id }));

  // The letter follows what is ticked and typed
  const key = JSON.stringify([missing, replyBy]);
  useEffect(() => {
    if (!canEdit) return;
    const timer = setTimeout(() => startPreview(async () => {
      const data = new FormData();
      Object.entries(fields).forEach(([k, v]) => data.append(k, v));
      const [items, day] = JSON.parse(key);
      data.append("missing", JSON.stringify(items));
      data.append("reply_by", day);
      const next = await previewLetter(data);
      if (next) setLetter(next);
    }), 400);
    return () => clearTimeout(timer);
  }, [key, canEdit, fields]);

  function tick(id: string, on: boolean) {
    const next = new Set(chosen);
    if (on) next.add(id);
    else next.delete(id);
    setChosen(next);
  }

  function add() {
    const name = typed.trim();
    if (name.length < 2 || others.includes(name)) return;
    setOthers([...others, name]);
    tick(`other:${name}`, true);
    setTyped("");
  }

  return (
    <div className="bd-ways">
      <form
        className="bd-ask-form"
        action={(data) => {
          if (missing.length === 0) return setProblem(s.noneChosen);
          if (byEmail && !EMAIL.test(email.trim())) return setProblem(s.badEmail);
          setProblem(null);
          data.set("missing", JSON.stringify(missing));
          data.set("email", byEmail ? email : "");
          data.set("reply_by", replyBy);
          formAction(data);
        }}
      >
        {Object.entries(fields).map(([name, value]) => <input key={name} type="hidden" name={name} value={value} />)}
        <section className="rg-section" aria-labelledby="ask-1">
          <div className="rg-head"><h2 id="ask-1">{t.step1}</h2></div>
          {all.map((r) => (
            <div key={r.id} className="bd-askRow">
              <input suppressHydrationWarning type="checkbox" id={r.id} checked={chosen.has(r.id)} disabled={!canEdit} onChange={(e) => tick(r.id, e.target.checked)} />
              <span className="min-w-0 break-words">
                <label htmlFor={r.id}><b>{r.title}</b></label> —{" "}
                <span
                  role="textbox"
                  aria-label={`${s.reason}: ${r.title}`}
                  title={s.reason}
                  data-placeholder={t.reasonHint}
                  className="bd-inline"
                  contentEditable={canEdit ? "plaintext-only" : false}
                  suppressContentEditableWarning
                  onKeyDown={(e) => { if (e.key === "Enter") e.preventDefault(); }}
                  onInput={(e) => { const text = e.currentTarget.textContent ?? ""; setReasons((old) => ({ ...old, [r.id]: text })); }}
                >
                  {r.reason}
                </span>
                <br />
                <span className="bd-muted">{r.from}</span>
              </span>
            </div>
          ))}
          <div className="flex gap-2 px-4 py-3">
            <input value={typed} maxLength={300} placeholder={s.addOther} aria-label={s.addOther} disabled={!canEdit} onChange={(e) => setTyped(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } }} className="bd-box" />
            <button type="button" className="rg-btn2 rg-small" disabled={!canEdit} onClick={add}>{t.add}</button>
          </div>
        </section>

        <section className="rg-section" aria-labelledby="ask-2">
          <div className="rg-head"><h2 id="ask-2">{t.step2}</h2></div>
          <div className="flex flex-col gap-3 px-4 py-3.5">
            <div role="radiogroup" aria-label={t.delivery} className="flex flex-wrap gap-x-4 gap-y-2 text-[0.8125rem]">
              {([true, false] as const).map((way) => (
                <label key={String(way)} className="flex items-center gap-1.5">
                  <input suppressHydrationWarning type="radio" name="way" checked={byEmail === way} disabled={!canEdit} onChange={() => setByEmail(way)} />
                  {way ? t.byEmail : t.byHand}
                </label>
              ))}
            </div>
            <div className="flex flex-wrap gap-3">
              <label className="bd-field flex-[2_1_13.75rem]">
                {fill(t.required, { name: t.email })}
                <input type="email" name="email" maxLength={320} required={byEmail} disabled={!canEdit || !byEmail} value={byEmail ? email : ""} onChange={(e) => setEmail(e.target.value)} />
              </label>
              <label className="bd-field flex-[1_1_8.75rem]">
                {fill(t.required, { name: t.replyBy })}
                <input type="date" name="reply_by" required disabled={!canEdit} min={earliest} max={latest} value={replyBy} onChange={(e) => setReplyBy(e.target.value)} />
              </label>
            </div>
            <div className="flex flex-wrap gap-2">
              <button type="submit" className="rg-btn bd-wide" disabled={!canEdit || pending} aria-busy={pending}>{byEmail ? t.send : t.given}</button>
              {canEdit && (
                <LetterFiles tenderId={fields.tender_id} bidId={fields.bid_id} labels={s} onProblem={setProblem}
                  body={() => {
                    setProblem(missing.length === 0 ? s.noneChosen : null);
                    return missing.length === 0 ? null : { missing, reply_by: replyBy || null };
                  }} />
              )}
            </div>
            {problem ? <p role="alert" className="bd-refused">{problem}</p> : <Refused state={state} errors={errors} />}
          </div>
        </section>

        <section className="rg-section" aria-labelledby="ask-3">
          <div className="rg-head"><h2 id="ask-3">{t.step3}</h2></div>
          <p className="bd-afterText">{rich(t.after, { verify: <b>{t.verify}</b>, state: <i>{t.stateAfter}</i> })}</p>
        </section>
      </form>
      <section aria-label={t.preview} className="bd-letterDesk">
        <LetterPaper letter={letter} waiting={canEdit ? t.making : t.noLetter} />
      </section>
    </div>
  );
}
