"use client";

import { AlertCircle, Ban, Check, ChevronDown, CircleAlert, CircleCheck, CircleX, CopyCheck, ExternalLink, Loader2, RotateCcw, X } from "lucide-react";
import { useRouter } from "next/navigation";
import { useActionState, useEffect, useState } from "react";

import { Pill } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { PageView } from "@/components/verification/page-view";
import type { ActionState } from "@/lib/evaluation-actions";
import { fill } from "@/lib/format";
import { pageLink } from "@/lib/page-link";
import { decideSignature } from "@/lib/signature-actions";
import type { Signature, SignatureStatus, SignerSide } from "@/lib/signatures";
import { cn } from "@/lib/utils";

const SIDES: SignerSide[] = ["department", "bidder", "other"];
const GROUPS: SignatureStatus[] = ["review", "matched", "approved", "rejected", "not_signature"];
const LOOK = {
  review: { Icon: CircleAlert, colour: "text-warning" },
  approved: { Icon: CircleCheck, colour: "text-success" },
  matched: { Icon: CopyCheck, colour: "text-success" },
  rejected: { Icon: CircleX, colour: "text-danger" },
  not_signature: { Icon: Ban, colour: "text-muted-foreground" },
} as const;
const SAME = 0.88; // as in the backend (signature_review.py): these pass by themselves
const EVERY_MS = 2500;
const STOP_AFTER_MS = 20 * 60_000;

export type SignatureLabels = Record<
  | "all" | "nothingLeft" | "pageOf" | "whose" | "approve" | "approveMore" | "wrong" | "notSignature" | "undo" | "likeApproved" | "likeRejected"
  | "different" | "passedWith" | "similar" | "similarHint" | "tick" | "pickOne" | "picture" | "newTab",
  string
> & { sides: Record<SignerSide, string>; groups: Record<SignatureStatus, string>; hints: Record<SignatureStatus, string> };

type Place = React.ComponentProps<typeof PageView>["labels"];

/** While the files are searched: ask the server again every few seconds. */
export function RefreshWhile({ running }: { running: boolean }) {
  const router = useRouter();
  useEffect(() => {
    if (!running) return;
    const started = Date.now();
    const timer = setInterval(() => {
      if (Date.now() - started > STOP_AFTER_MS) clearInterval(timer);
      else router.refresh();
    }, EVERY_MS);
    return () => clearInterval(timer);
  }, [running, router]);
  return null;
}

/**
 * The officer's desk for signatures: the ones to look at on the left, the page they are on beside
 * them. Approving one also passes those that are almost the same picture.
 */
export function SignatureBoard({
  signatures,
  files,
  fields,
  canDecide,
  labels,
  pageLabels,
  errors,
}: {
  signatures: Signature[];
  files: Record<string, string>; // document id -> file name
  fields: { locale: string; tender_id: string; bid_id: string };
  canDecide: boolean;
  labels: SignatureLabels;
  pageLabels: Place;
  errors: Record<NonNullable<ActionState["error"]>, string>;
}) {
  const [side, setSide] = useState<SignerSide | "all">("all");
  const [picked, setPicked] = useState<string | null>(null);
  const [opened, setOpened] = useState<Partial<Record<SignatureStatus, boolean>>>({});

  const shown = signatures.filter((s) => side === "all" || s.side === side);
  // First the ones whose approval settles the most others
  const of = (status: SignatureStatus) =>
    shown.filter((s) => s.status === status).sort((a, b) => b.would_pass - a.would_pass || b.similar.length - a.similar.length || a.page - b.page);
  const review = of("review");
  const current = shown.find((s) => s.id === picked) ?? review[0] ?? null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap gap-2" role="group" aria-label={labels.whose}>
        {(["all", ...SIDES] as const).map((s) => {
          const own = signatures.filter((x) => s === "all" || x.side === s);
          return (
            <Button key={s} type="button" size="sm" variant={side === s ? "default" : "outline"} aria-pressed={side === s} disabled={own.length === 0}
              onClick={() => { setSide(s); setPicked(null); }}>
              {s === "all" ? labels.all : labels.sides[s]} ({own.length})
            </Button>
          );
        })}
      </div>
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <div className="min-w-0 space-y-6">
          {GROUPS.map((status) => {
            const rows = of(status);
            if (rows.length === 0 && status !== "review") return null;
            const open = opened[status] ?? (status === "review" || rows.some((s) => s.id === current?.id));
            const { Icon, colour } = LOOK[status];
            return (
              <section key={status} className="space-y-2">
                <button type="button" aria-expanded={open} onClick={() => setOpened({ ...opened, [status]: !open })}
                  className="flex items-center gap-2 text-left text-lg font-semibold">
                  <ChevronDown className={cn("size-5 shrink-0 transition-transform", !open && "-rotate-90")} aria-hidden />
                  <Icon className={cn("size-5 shrink-0", colour)} aria-hidden />
                  {fill(labels.groups[status], { n: rows.length })}
                </button>
                {open && (
                  <>
                    <p className="text-sm text-muted-foreground">{rows.length > 0 ? labels.hints[status] : labels.nothingLeft}</p>
                    <ol className="space-y-2">
                      {rows.map((s) => (
                        // A new key after a decision gives a fresh form
                        <Row key={`${s.id} ${s.status}`} signature={s} open={s.id === current?.id} fields={fields} canDecide={canDecide}
                          labels={labels} errors={errors} onOpen={() => setPicked(s.id)} onDecided={() => setPicked(null)} />
                      ))}
                    </ol>
                  </>
                )}
              </section>
            );
          })}
        </div>
        <div className="min-w-0 lg:sticky lg:top-4">
          {current ? (
            <div className="space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <p className="min-w-0 flex-1 truncate font-medium" title={files[current.document_id]}>{files[current.document_id]}</p>
                <a href={pageLink(fields.locale, fields.tender_id, current)} target="_blank" rel="noopener"
                  className="inline-flex items-center gap-1 text-sm text-primary underline">
                  <ExternalLink className="size-4" aria-hidden />{labels.newTab}
                </a>
              </div>
              <PageView key={current.id} documentId={current.document_id} page={current.page} labels={pageLabels}
                marks={[{ id: current.id, page: current.page, boxes: [current.box], active: true }]} />
            </div>
          ) : (
            <p className="rounded-xl border border-dashed p-8 text-center text-muted-foreground">{labels.pickOne}</p>
          )}
        </div>
      </div>
    </div>
  );
}

function Row({
  signature: s, open, fields, canDecide, labels, errors, onOpen, onDecided,
}: {
  signature: Signature;
  open: boolean;
  fields: { locale: string; tender_id: string; bid_id: string };
  canDecide: boolean;
  labels: SignatureLabels;
  errors: Record<NonNullable<ActionState["error"]>, string>;
  onOpen: () => void;
  onDecided: () => void;
}) {
  const percent = s.like ? Math.floor(s.like.alike * 100) : 0;
  const hint = !s.like ? (s.status === "review" ? labels.different : null)
    : fill(s.status === "matched" || s.status === "not_signature" ? labels.passedWith : s.like.status === "rejected" ? labels.likeRejected : labels.likeApproved,
        { n: s.like.page, percent });
  const title = [fill(labels.pageOf, { n: s.page }), s.label].filter(Boolean).join(" · ");
  return (
    <li className={cn("rounded-xl border bg-card", open && "border-primary ring-1 ring-primary")}>
      <button type="button" aria-expanded={open} onClick={onOpen} className="flex w-full items-center gap-3 p-3 text-left">
        <span className={cn("grid shrink-0 place-items-center overflow-hidden rounded-lg border bg-white", open ? "h-28 w-44" : "h-16 w-28")}>
          {/* A private, per-user picture: next/image would cache it on the server. */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={`/api/tenders/${fields.tender_id}/bids/${fields.bid_id}/signatures/${s.id}`} alt={fill(labels.picture, { n: s.page })}
            loading="lazy" className="max-h-full max-w-full object-contain" />
        </span>
        <span className="min-w-0 flex-1 space-y-1">
          <span className="block font-medium break-words">{title}</span>
          <Pill tone={s.side === "other" ? "neutral" : "info"} label={labels.sides[s.side]} />
          {hint && <span className={cn("block text-sm", s.like?.status === "rejected" ? "text-danger" : "text-muted-foreground")}>{hint}</span>}
        </span>
      </button>
      {open && canDecide && <Decide signature={s} fields={fields} labels={labels} errors={errors} onDecided={onDecided} />}
    </li>
  );
}

function Decide({
  signature: s, fields, labels, errors, onDecided,
}: {
  signature: Signature;
  fields: { locale: string; tender_id: string; bid_id: string };
  labels: SignatureLabels;
  errors: Record<NonNullable<ActionState["error"]>, string>;
  onDecided: () => void;
}) {
  const [side, setSide] = useState<SignerSide>(s.side);
  const [ticked, setTicked] = useState<string[]>([]);
  const [sent, setSent] = useState<string | null>(null);
  const [state, action, pending] = useActionState(async (prev: ActionState, formData: FormData) => {
    setSent(String(formData.get("status")));
    const next = await decideSignature(prev, formData);
    if (next.ok) onDecided(); // the next one opens by itself
    return next;
  }, {});
  const waiting = s.status === "review";
  // The ticked ones, and the ones that pass by themselves
  const more = ticked.length + Math.max(0, s.would_pass - s.similar.filter((one) => one.alike >= SAME && ticked.includes(one.id)).length);
  const button = (status: string, label: string, Icon: typeof Check, variant: "default" | "outline") => (
    <Button type="submit" name="status" value={status} variant={variant} disabled={pending}>
      {pending && sent === status ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Icon className="size-4" aria-hidden />}
      {label}
    </Button>
  );
  return (
    <form action={action} className="space-y-3 border-t p-3">
      {Object.entries({ ...fields, signature_id: s.id, side }).map(([name, value]) => (
        <input key={name} type="hidden" name={name} value={value} />
      ))}
      {waiting && (
        <div className="flex flex-wrap items-center gap-2" role="radiogroup" aria-label={labels.whose}>
          <span className="text-sm text-muted-foreground">{labels.whose}</span>
          {SIDES.map((one) => (
            <Button key={one} type="button" size="sm" role="radio" aria-checked={side === one} variant={side === one ? "secondary" : "ghost"}
              className={cn("border", side === one && "border-primary")} onClick={() => setSide(one)}>
              {side === one && <Check className="size-3.5" aria-hidden />}{labels.sides[one]}
            </Button>
          ))}
        </div>
      )}
      {waiting && s.similar.length > 0 && (
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">{labels.similar}</legend>
          <p className="text-sm text-muted-foreground">{labels.similarHint}</p>
          <div className="grid max-h-80 grid-cols-2 gap-2 overflow-y-auto p-0.5 sm:grid-cols-3">
            {s.similar.map((one) => {
              const on = ticked.includes(one.id);
              return (
                <label key={one.id} className={cn("cursor-pointer space-y-1 rounded-lg border p-2 text-sm has-focus-visible:ring-[3px] has-focus-visible:ring-ring/50", on && "border-primary bg-secondary/50")}>
                  <span className="grid h-16 place-items-center overflow-hidden rounded bg-white">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img src={`/api/tenders/${fields.tender_id}/bids/${fields.bid_id}/signatures/${one.id}`} alt={fill(labels.picture, { n: one.page })}
                      loading="lazy" className="max-h-full max-w-full object-contain" />
                  </span>
                  <span className="flex items-center gap-2">
                    <input type="checkbox" name="also" value={one.id} checked={on} className="size-4 accent-primary"
                      onChange={() => setTicked(on ? ticked.filter((id) => id !== one.id) : [...ticked, one.id])} />
                    {fill(labels.tick, { n: one.page, percent: Math.floor(one.alike * 100) })}
                  </span>
                </label>
              );
            })}
          </div>
        </fieldset>
      )}
      <div className="flex flex-wrap gap-2">
        {(waiting || s.status === "matched") &&
          button("approved", more > 0 ? fill(labels.approveMore, { n: more + 1 }) : labels.approve, Check, "default")}
        {(waiting || s.status === "matched") && button("rejected", labels.wrong, X, "outline")}
        {waiting && button("not_signature", labels.notSignature, Ban, "outline")}
        {!waiting && button("review", labels.undo, RotateCcw, "outline")}
      </div>
      {state.error && (
        <p role="alert" className="flex items-start gap-2 rounded-xl bg-danger-soft p-3 text-sm text-danger">
          <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span>{errors[state.error]}{state.detail && <span className="block font-medium">{state.detail}</span>}</span>
        </p>
      )}
    </form>
  );
}
