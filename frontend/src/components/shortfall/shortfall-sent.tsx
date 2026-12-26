"use client";

import { useActionState, useState } from "react";

import { BidAction, Refused, type ActionErrors } from "@/components/bid/bid-action";
import { rich } from "@/components/paper";
import type { Dictionary } from "@/i18n/dictionaries";
import { deleteBidDocument } from "@/lib/evaluation-actions";
import { fill, formatDay } from "@/lib/format";
import { resendShortfall, verifyShortfall } from "@/lib/shortfall-actions";
import type { LetterText, Shortfall } from "@/lib/shortfall-api";
import { cn } from "@/lib/utils";

import { ItemUpload } from "./item-upload";
import { LetterFiles } from "./letter-files";
import { LetterPaper } from "./letter-paper";

const MAIL = { queued: "rg-teal", sent: "rg-green", failed: "rg-red", by_hand: "rg-green" } as const;

/** After the request went out: what was asked for, how it went, the files that came, and the end. */
export function ShortfallSent({
  fields,
  shortfall,
  titles,
  from,
  letter,
  canEdit,
  texts: t,
  words: s,
  upload,
  remove,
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
  upload: Dictionary["upload"];
  remove: { label: string; confirm: string };
  errors: ActionErrors;
}) {
  const [problem, setProblem] = useState<string | null>(null);
  const [email, setEmail] = useState(shortfall.email ?? "");
  const [state, resend, sending] = useActionState(resendShortfall, {});
  const open = shortfall.resolved_at === null;
  const editable = open && canEdit;
  const failed = shortfall.email_status === "failed";
  const named = new Set(shortfall.missing.flatMap((m) => m.documents));
  const lines = [
    ...shortfall.missing.map((m, i) => ({ item: i as number | undefined, name: titles[i], received: m.received, files: shortfall.documents.filter((d) => m.documents.includes(d.id)) })),
    { item: undefined, name: s.otherOption, received: false, files: shortfall.documents.filter((d) => !named.has(d.id)) },
  ];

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
            {open ? rich(t.after, { verify: <b>{t.verify}</b>, state: <i>{t.stateAfter}</i> }) : fill(s.resolved, { date: formatDay(shortfall.resolved_at ?? "") })}
          </p>
          {lines.filter((line) => line.item !== undefined || editable || line.files.length > 0).map((line, i) => (
            <div key={i} className="bd-reply">
              <b className="min-w-0 flex-1 break-words">{line.name}</b>
              {line.item !== undefined && (!open || line.files.length > 0) && (
                <span className={cn("rg-tag", (open ? line.files.length > 0 : line.received) ? "rg-green" : "rg-red")}>
                  {(open ? line.files.length > 0 : line.received) ? s.received : s.notReceived}
                </span>
              )}
              {editable && <ItemUpload tenderId={fields.tender_id} bidId={fields.bid_id} item={line.item} name={line.name} labels={upload} />}
              {line.files.map((file) => (
                <span key={file.id} className="flex basis-full flex-wrap items-center gap-x-3">
                  <a href={`/api/documents/${file.id}/download?view=1`} target="_blank" rel="noopener" className="rg-link min-w-0 break-words">{file.original_filename}</a>
                  {editable && (
                    <BidAction action={deleteBidDocument} fields={{ ...fields, document_id: file.id }} label={remove.label} danger
                      confirm={fill(remove.confirm, { file: file.original_filename })} buttonClass="bd-linkButton" errors={errors} />
                  )}
                </span>
              ))}
            </div>
          ))}
          {editable && (
            <div className="px-4 pb-3.5">
              <BidAction action={verifyShortfall} fields={fields} label={t.verify} confirm={s.verifyConfirm} buttonClass="rg-btn bd-wide" errors={errors} />
            </div>
          )}
        </section>
      </div>
      <section aria-label={t.preview} className="bd-letterDesk">
        <LetterPaper letter={letter} waiting={t.noLetter} />
      </section>
    </div>
  );
}
