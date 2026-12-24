"use client";

import { AlertCircle, Check, Eye, EyeOff, Loader2, MailWarning, Plus, Send, X } from "lucide-react";
import { useActionState, useEffect, useState, useTransition } from "react";

import { LetterDownloads } from "@/components/shortfall/letter-downloads";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { ActionState } from "@/lib/evaluation-actions";
import { previewShortfall, raiseShortfall } from "@/lib/shortfall-actions";
import type { ShortfallItem } from "@/lib/shortfall-api";

export type ShortfallLabels = {
  add: string;
  title: string;
  intro: string;
  fromResults: string;
  other: string;
  addOther: string;
  otherPlaceholder: string;
  remove: string;
  email: string;
  replyBy: string;
  preview: string;
  hidePreview: string;
  send: string;
  noneChosen: string;
  badEmail: string;
  cancel: string;
  reason: string;
  letter: string;
  letterHint: string;
  word: string;
  pdf: string;
  downloadFailed: string;
  emailHint: string;
  shared: string;
  sharedHint: string;
  notMet: string;
  notVerified: string;
};

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

/**
 * "Add to shortfall": the officer ticks the missing documents (the requirements that are not
 * met or unclear come ticked, with a reason to edit; one that the system finds in order by now
 * comes unticked) and adds any others by name. Then either
 * downloads the letter and shares it by hand, or types the bidder's email and sends it. Both
 * are a fixed English text made by the backend; the preview shows the email.
 */
/** A day in India, as the date field writes it (YYYY-MM-DD): today, or `ahead` days later. */
function indianDay(ahead: number): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(new Date(Date.now() + ahead * 86_400_000));
}

export function ShortfallDialog({
  fields,
  suggestions,
  names,
  labels,
  errors,
}: {
  fields: { locale: string; tender_id: string; bid_id: string };
  suggestions: ShortfallItem[];
  names: Record<string, string>; // by criterion, in the officer's language; the letter keeps the English one
  labels: ShortfallLabels;
  errors: Record<NonNullable<ActionState["error"]>, string>;
}) {
  const [open, setOpen] = useState(false);
  const [chosen, setChosen] = useState<Set<string>>(() => new Set(suggestions.filter((s) => s.ticked).map((s) => s.criterion_id)));
  const [reasons, setReasons] = useState<Record<string, string>>({}); // only the edited ones
  const [others, setOthers] = useState<string[]>([]);
  const [email, setEmail] = useState("");
  const [replyBy, setReplyBy] = useState("");
  const [[earliest, latest]] = useState(() => [indianDay(0), indianDay(365)]); // the API allows the same
  const [problem, setProblem] = useState<string | null>(null);
  const [preview, setPreview] = useState<{ subject: string; text: string } | null>(null);
  const [showPreview, setShowPreview] = useState(false);
  const [previewing, startPreview] = useTransition();
  const [state, formAction, pending] = useActionState(raiseShortfall, {});

  const missing = [
    ...suggestions.filter((s) => chosen.has(s.criterion_id))
      .map((s) => ({ name: s.name, reason: reasons[s.criterion_id] ?? s.reason, criterion_id: s.criterion_id })),
    ...others.map((name) => name.trim()).filter((name) => name.length > 1).map((name) => ({ name, reason: "", criterion_id: null })),
  ];

  function form(): FormData {
    const data = new FormData();
    Object.entries(fields).forEach(([k, v]) => data.append(k, v));
    data.append("missing", JSON.stringify(missing));
    data.append("reply_by", replyBy);
    data.append("email", email);
    return data;
  }

  function togglePreview() {
    if (showPreview) {
      setShowPreview(false);
      return;
    }
    setShowPreview(true);
    startPreview(async () => setPreview(await previewShortfall(form())));
  }

  // Keep an open preview in step with what is ticked and typed
  const key = JSON.stringify([missing, replyBy]);
  useEffect(() => {
    if (!showPreview) return;
    const timer = setTimeout(() => startPreview(async () => setPreview(await previewShortfall(form()))), 400);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, showPreview]);

  // Once sent it closes: the page refreshes and shows the shortfall instead of this button
  return (
    <Dialog open={open && !state.ok} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="outline" size="lg">
          <MailWarning className="size-5" aria-hidden />
          {labels.add}
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{labels.title}</DialogTitle>
          <DialogDescription>{labels.intro}</DialogDescription>
        </DialogHeader>

        <form
          action={(data) => {
            if (missing.length === 0) return setProblem(labels.noneChosen);
            if (email.trim() && !EMAIL.test(email.trim())) return setProblem(labels.badEmail);
            setProblem(null);
            data.set("missing", JSON.stringify(missing));
            formAction(data);
          }}
          className="space-y-5"
        >
          {Object.entries(fields).map(([name, value]) => (
            <input key={name} type="hidden" name={name} value={value} />
          ))}

          {suggestions.length > 0 && (
            <fieldset className="space-y-2">
              <legend className="mb-1 text-sm font-semibold">{labels.fromResults}</legend>
              {suggestions.map((s) => (
                <div key={s.criterion_id} className="space-y-2 rounded-lg border p-3 text-[15px]">
                <label className="flex items-start gap-3">
                  <input suppressHydrationWarning
                    type="checkbox"
                    className="mt-1 size-4 shrink-0 accent-primary"
                    checked={chosen.has(s.criterion_id)}
                    onChange={(e) => {
                      const next = new Set(chosen);
                      if (e.target.checked) next.add(s.criterion_id);
                      else next.delete(s.criterion_id);
                      setChosen(next);
                    }}
                  />
                  <span>{names[s.criterion_id] ?? s.name} <span className="text-sm whitespace-nowrap text-muted-foreground">({s.status === "Not verified" ? labels.notVerified : labels.notMet})</span></span>
                </label>
                {chosen.has(s.criterion_id) && (
                  <Textarea aria-label={`${labels.reason}: ${names[s.criterion_id] ?? s.name}`} placeholder={labels.reason} maxLength={600}
                    value={reasons[s.criterion_id] ?? s.reason}
                    onChange={(e) => setReasons((old) => ({ ...old, [s.criterion_id]: e.target.value }))}
                    className="min-h-14 text-sm" />
                )}
                </div>
              ))}
            </fieldset>
          )}

          <fieldset className="space-y-2">
            <legend className="mb-1 text-sm font-semibold">{labels.other}</legend>
            {others.map((value, i) => (
              <div key={i} className="flex items-center gap-2">
                <Input
                  value={value}
                  maxLength={300}
                  placeholder={labels.otherPlaceholder}
                  onChange={(e) => setOthers(others.map((o, j) => (j === i ? e.target.value : o)))}
                  className="h-11"
                />
                <Button type="button" variant="ghost" size="sm" aria-label={labels.remove}
                  onClick={() => setOthers(others.filter((_, j) => j !== i))}>
                  <X className="size-4" aria-hidden />
                </Button>
              </div>
            ))}
            <Button type="button" variant="outline" size="sm" onClick={() => setOthers([...others, ""])}>
              <Plus className="size-4" aria-hidden />
              {labels.addOther}
            </Button>
          </fieldset>

          <div className="space-y-2 rounded-xl border bg-muted/40 p-4">
            <p className="font-semibold">{labels.letter}</p>
            <p className="text-sm text-muted-foreground">{labels.letterHint}</p>
            <LetterDownloads tenderId={fields.tender_id} bidId={fields.bid_id} labels={labels}
              body={() => {
                setProblem(missing.length === 0 ? labels.noneChosen : null);
                return missing.length === 0 ? null : { missing, reply_by: replyBy || null };
              }} />
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="shortfall-email">{labels.email}</Label>
              <Input id="shortfall-email" name="email" type="email" maxLength={320} value={email}
                onChange={(e) => setEmail(e.target.value)} className="h-11" />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="shortfall-reply-by">{labels.replyBy}</Label>
              <Input id="shortfall-reply-by" name="reply_by" type="date" value={replyBy} min={earliest} max={latest}
                onChange={(e) => setReplyBy(e.target.value)} className="h-11" />
            </div>
            <p className="text-sm text-muted-foreground sm:col-span-2">{email.trim() ? labels.emailHint : labels.sharedHint}</p>
          </div>

          {email.trim() && <div className="space-y-2">
            <Button type="button" variant="ghost" size="sm" onClick={togglePreview}>
              {showPreview ? <EyeOff className="size-4" aria-hidden /> : <Eye className="size-4" aria-hidden />}
              {showPreview ? labels.hidePreview : labels.preview}
            </Button>
            {showPreview && (
              <div className="rounded-xl border bg-muted/40 p-4 text-sm">
                {previewing && !preview ? (
                  <Loader2 className="size-4 animate-spin" aria-hidden />
                ) : preview ? (
                  <>
                    <p className="mb-2 font-semibold">{preview.subject}</p>
                    <pre className="whitespace-pre-wrap font-sans">{preview.text}</pre>
                  </>
                ) : null}
              </div>
            )}
          </div>}

          {(problem || state.error) && (
            <p role="alert" className="flex items-start gap-2 rounded-xl bg-danger-soft p-3 text-sm text-danger">
              <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
              <span>
                {problem ?? (state.error && errors[state.error])}
                {!problem && state.detail && <span className="block font-medium">{state.detail}</span>}
              </span>
            </p>
          )}

          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setOpen(false)}>{labels.cancel}</Button>
            <Button type="submit" disabled={pending}>
              {pending ? <Loader2 className="size-5 animate-spin" aria-hidden /> : email.trim() ? <Send className="size-5" aria-hidden /> : <Check className="size-5" aria-hidden />}
              {email.trim() ? labels.send : labels.shared}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
