"use client";

import Link from "next/link";
import { useActionState, useState } from "react";

import { Refused, type ActionErrors } from "@/components/bid/bid-action";
import { rich } from "@/components/paper";
import type { Dictionary } from "@/i18n/dictionaries";
import { fill, formatDay } from "@/lib/format";
import { resendShortfall } from "@/lib/shortfall-actions";
import type { LetterText, Shortfall } from "@/lib/shortfall-api";
import { cn } from "@/lib/utils";

import { LetterFiles } from "./letter-files";
import { LetterPaper } from "./letter-paper";

const MAIL = { queued: "rg-teal", sent: "rg-green", failed: "rg-red", by_hand: "rg-green" } as const;

/** After the request went out: what was asked for, and how it went. The files that come are uploaded on the results page. */
export function ShortfallSent({
  fields,
  shortfall,
  titles,
  from,
  letter,
  canEdit,
  texts: t,
  words: s,
  results,
  resultsLabel,
  errors,
}: {
  fields: { locale: string; tender_id: string; bid_id: string };
  shortfall: Shortfall;
  titles: string[]; // of each document asked for, in the officer's language
  from: string[]; // "From result C3"
  letter: LetterText | null;
  canEdit: boolean;
  texts: Dictionary["bidPage"]["shortfall"];
  words: Dictionary["shortfall"];
  results: string; // the results page
  resultsLabel: string;
  errors: ActionErrors;
}) {
  const [problem, setProblem] = useState<string | null>(null);
  const [email, setEmail] = useState(shortfall.email ?? "");
  const [state, resend, sending] = useActionState(resendShortfall, {});
  const open = shortfall.resolved_at === null;
  const editable = open && canEdit;
  const failed = shortfall.email_status === "failed";

  return (
    <div className="bd-ways">
      <div className="bd-ask-form">
        <section className="rg-section" aria-labelledby="ask-1">
          <div className="rg-head"><h2 id="ask-1">{t.step1}</h2></div>
          {shortfall.missing.map((m, i) => (
            <div key={i} className="bd-askRow">
              <input suppressHydrationWarning type="checkbox" checked disabled readOnly aria-label={titles[i]} />
              <span className="min-w-0 break-words">
                <b>{titles[i]}</b>{m.reason && <> — {m.reason}</>}
                {from[i] && <><br /><span className="bd-muted">{from[i]}</span></>}
              </span>
            </div>
          ))}
        </section>

        <section className="rg-section" aria-labelledby="ask-2">
          <div className="rg-head"><h2 id="ask-2">{t.step2}</h2></div>
          <form action={resend} className="flex flex-col gap-3 px-4 py-3.5">
            {Object.entries(fields).map(([name, value]) => <input key={name} type="hidden" name={name} value={value} />)}
            <div role="radiogroup" aria-label={t.delivery} className="flex flex-wrap gap-x-4 gap-y-2 text-[0.8125rem]">
              {([true, false] as const).map((way) => (
                <label key={String(way)} className="flex items-center gap-1.5">
                  <input suppressHydrationWarning type="radio" checked={(shortfall.email !== null) === way} disabled readOnly />
                  {way ? t.byEmail : t.byHand}
                </label>
              ))}
            </div>
            <div className="flex flex-wrap gap-3">
              <label className="bd-field flex-[2_1_13.75rem]">
                {t.email}
                <input type="email" name="email" maxLength={320} required readOnly={!failed || !editable} value={email} onChange={(e) => setEmail(e.target.value)} />
              </label>
              <label className="bd-field flex-[1_1_8.75rem]">
                {t.replyBy}
                <input type="date" readOnly value={shortfall.reply_by ?? ""} />
              </label>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <span role="status" className={cn("rg-tag", MAIL[shortfall.email_status])}>{s.emailStatus[shortfall.email_status]}</span>
              <span className="mr-1 text-[0.8125rem] text-[#64625d]">{formatDay(shortfall.sent_at ?? shortfall.created_at)}</span>
              {failed && editable && <button type="submit" className="rg-btn bd-wide" disabled={sending} aria-busy={sending}>{s.resend}</button>}
              {canEdit && <LetterFiles tenderId={fields.tender_id} bidId={fields.bid_id} labels={s} onProblem={setProblem} />}
            </div>
            {failed && <p role="alert" className="bd-refused">{shortfall.email_error ?? s.emailStatus.failed}</p>}
            {problem && <p role="alert" className="bd-refused">{problem}</p>}
            <Refused state={state} errors={errors} />
          </form>
        </section>

        <section className="rg-section" aria-labelledby="ask-3">
          <div className="rg-head"><h2 id="ask-3">{t.step3}</h2></div>
          <p className="bd-afterText">
            {open ? rich(t.onResults, { results: <Link href={results} className="rg-link font-semibold">{resultsLabel}</Link> }) : fill(s.resolved, { date: formatDay(shortfall.resolved_at ?? "") })}
          </p>
        </section>
      </div>
      <section aria-label={t.preview} className="bd-letterDesk">
        <LetterPaper letter={letter} waiting={t.noLetter} />
      </section>
    </div>
  );
}
