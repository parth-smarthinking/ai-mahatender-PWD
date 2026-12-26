"use client";

import { useActionState, useState } from "react";

import { BidAction, Refused, type ActionErrors } from "@/components/bid/bid-action";
import { rich } from "@/components/paper";
import type { Dictionary } from "@/i18n/dictionaries";
import { fill, formatDay } from "@/lib/format";
import { pageLink } from "@/lib/page-link";
import { decideSignature, findSignatures } from "@/lib/signature-actions";
import { toReview, type Signature, type SignatureList, type SignatureStatus, type SignerSide } from "@/lib/signatures";
import { cn } from "@/lib/utils";

type Texts = Dictionary["bidPage"]["signatures"];
type Words = Dictionary["flow"]["signatures"];
type Fields = { locale: string; tender_id: string; bid_id: string };

const SIDES: SignerSide[] = ["department", "bidder", "other"];
const ORDER: SignatureStatus[] = ["review", "matched", "approved", "rejected", "not_signature"];
const TAG: Record<SignatureStatus, string> = {
  review: "rg-amber", matched: "rg-green", approved: "rg-green", rejected: "rg-red", not_signature: "rg-grey",
};

/** Every signature found in the bidder's files, the ones to look at first. Approving one also
 *  passes those that are almost the same picture. */
export function SignatureBoard({
  list,
  papers,
  files,
  fields,
  canDecide,
  texts: t,
  words: w,
  errors,
}: {
  list: SignatureList;
  papers: Record<string, string>; // signature id -> the paper it is on: "Bid capacity statement"
  files: number; // searched
  fields: Fields;
  canDecide: boolean;
  texts: Texts;
  words: Words;
  errors: ActionErrors;
}) {
  const left = toReview(list);
  const total = list.signatures.length;
  const [chosen, setChosen] = useState<"review" | "all" | null>(null);
  const shows = chosen ?? (left > 0 ? "review" : "all");
  const count = (status: SignatureStatus) => list.signatures.filter((s) => s.status === status).length;
  // First the ones whose approval settles the most others
  const shown = list.signatures
    .filter((s) => shows === "all" || s.status === "review")
    .sort((a, b) => ORDER.indexOf(a.status) - ORDER.indexOf(b.status) || b.would_pass - a.would_pass || a.page - b.page);
  const running = list.state === "running";
  const parts = [
    fill(t.found, { n: total, files }),
    ...(["approved", "matched", "rejected", "not_signature"] as const).filter((s) => count(s) > 0).map((s) => fill(t.counts[s], { n: count(s) })),
  ];

  return (
    <>
      <div className="bd-bar">
        <span role="status" className="flex-1 basis-[16.25rem] text-[0.8125rem]">
          {running ? <b>{fill(w.searching, { n: list.percent })}</b>
            : list.state === "none" ? w.notYet
            : list.state === "failed" ? <b className="bd-amber">{w.failed}</b>
            : <b>{t.finished}</b>}{" "}
          {list.state === "done" && total === 0 && w.nobody}
          {total > 0 && <>{parts.join(" · ")}{left > 0 && <> · <b className="bd-amber">{fill(t.left, { n: left })}</b></>}</>}
        </span>
        {total > 0 && (
          <div role="group" aria-label={t.filter} className="bd-switch">
            {(["review", "all"] as const).map((one) => (
              <button key={one} type="button" aria-pressed={shows === one} onClick={() => setChosen(one)}>
                {fill(t.show[one], { n: one === "review" ? left : total })}
              </button>
            ))}
          </div>
        )}
        {canDecide && !running && (
          <BidAction action={findSignatures} fields={fields} label={list.state === "none" ? w.find : w.findAgain} buttonClass="rg-btn2 bd-low" errors={errors} />
        )}
      </div>
      {shown.length > 0 && (
        <div className="bd-cards">
          {shown.map((s) => (
            // A new key after a decision gives a fresh card
            <Card key={`${s.id} ${s.status}`} signature={s} paper={papers[s.id]} fields={fields} canDecide={canDecide && !running} texts={t} words={w} errors={errors} />
          ))}
        </div>
      )}
      {total > 0 && shown.length === 0 && <p className="bd-note">{w.nothingLeft}</p>}
    </>
  );
}

function Card({
  signature: s, paper, fields, canDecide, texts: t, words: w, errors,
}: {
  signature: Signature;
  paper: string;
  fields: Fields;
  canDecide: boolean;
  texts: Texts;
  words: Words;
  errors: ActionErrors;
}) {
  const [side, setSide] = useState<SignerSide>(s.side);
  const [state, action, pending] = useActionState(decideSignature, {});
  const waiting = s.status === "review";
  const page = pageLink(fields.locale, fields.tender_id, s) + `&box=${s.box.map((n) => n.toFixed(4)).join(",")}`;
  const percent = (share: number) => Math.floor(share * 100);
  const alike = s.like
    ? fill(s.like.status === "rejected" ? t.likeRejected : t.likeApproved, { n: s.like.page, percent: percent(s.like.alike) })
    : fill(s.similar.length > 0 ? t.likeOthers : t.likeNone, { n: s.similar.length, percent: percent(Math.max(0, ...s.similar.map((one) => one.alike))) });

  return (
    <article className="bd-card" data-waiting={waiting}>
      <a href={page} target="_blank" rel="noopener" className="bd-crop" title={w.newTab}>
        {/* A private, per-user picture: next/image would cache it on the server. */}
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={`/api/tenders/${fields.tender_id}/bids/${fields.bid_id}/signatures/${s.id}`} alt={fill(w.picture, { n: s.page })} />
      </a>
      <form action={action} className="bd-cardBody">
        {Object.entries({ ...fields, signature_id: s.id, side }).map(([name, value]) => <input key={name} type="hidden" name={name} value={value} />)}
        <div className="flex justify-between gap-2">
          <b className="min-w-0 text-[0.8125rem] break-words">{paper} · {fill(t.page, { n: s.page })}</b>
          <span className={cn("bd-tag", TAG[s.status])}>{t.states[s.status]}</span>
        </div>
        {waiting ? (
          <>
            <span className="bd-muted">
              {s.label && <>{fill(t.label, { label: s.label })} · </>}
              {rich(t.side, {
                side: canDecide ? (
                  <select suppressHydrationWarning aria-label={w.whose} title={w.whose} value={side} onChange={(e) => setSide(e.target.value as SignerSide)} className="bd-word">
                    {SIDES.map((one) => <option key={one} value={one}>{t.sides[one]}</option>)}
                  </select>
                ) : <b>{t.sides[s.side]}</b>,
              })}
            </span>
            <span className={s.like?.status === "rejected" ? "bd-red font-semibold" : s.like || s.similar.length > 0 ? "font-semibold text-[#1f4f4b]" : "bd-muted"}>{alike}</span>
            {canDecide && (
              <div className="flex flex-wrap gap-1.5">
                <button name="status" value="approved" disabled={pending} className="bd-approve">
                  {s.would_pass > 0 ? fill(t.approveMore, { n: s.would_pass }) : w.approve}
                </button>
                <button name="status" value="rejected" disabled={pending} className="bd-reject">{t.reject}</button>
                <button name="status" value="not_signature" disabled={pending} className="rg-btn2 bd-low">{w.notSignature}</button>
              </div>
            )}
          </>
        ) : (
          <>
            <span className="bd-muted">
              {[
                fill(t.side, { side: t.sides[s.side] }),
                s.by_officer && s.decided_at
                  ? s.decided_by ? fill(t.by, { name: s.decided_by, date: formatDay(s.decided_at) }) : formatDay(s.decided_at)
                  : s.like && alike,
              ].filter(Boolean).join(" · ")}
            </span>
            {canDecide && (
              <button name="status" value="review" disabled={pending} className="bd-linkButton self-start">{t.change}</button>
            )}
          </>
        )}
        <Refused state={state} errors={errors} />
      </form>
    </article>
  );
}
