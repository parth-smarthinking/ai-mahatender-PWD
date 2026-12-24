import { CircleAlert, CircleCheck, FileWarning, Info, Loader2, RotateCw, ShieldCheck, Trash2 } from "lucide-react";

import { ActionButton } from "@/components/action-button";
import { AutoRefresh } from "@/components/auto-refresh";
import { LetterDownloads } from "@/components/shortfall/letter-downloads";
import { DocumentUploader } from "@/components/document-uploader";
import { Pill } from "@/components/status-badge";
import type { getDictionary } from "@/i18n/dictionaries";
import { deleteBidDocument } from "@/lib/evaluation-actions";
import { fill } from "@/lib/format";
import { resendShortfall, verifyShortfall } from "@/lib/shortfall-actions";
import type { Shortfall } from "@/lib/shortfall-api";

const day = (iso: string, locale: string) =>
  new Date(iso).toLocaleDateString(locale === "mr" ? "mr-IN" : "en-IN", { day: "numeric", month: "short", year: "numeric" });

/**
 * The bid's shortfall, kept small: the email's state, one uploader whose list names only the
 * documents asked for (and "Other"), the files uploaded so far, and Verify. No AI.
 */
export function ShortfallPanel({
  dict,
  fields,
  shortfall,
  canEdit,
}: {
  dict: Awaited<ReturnType<typeof getDictionary>>;
  fields: { locale: string; tender_id: string; bid_id: string };
  shortfall: Shortfall;
  canEdit: boolean;
}) {
  const s = dict.shortfall;
  const locale = fields.locale;
  const open = shortfall.resolved_at === null;
  const editable = open && canEdit;
  // Which document each uploaded file is for: its name, or "Other"
  const forFile = (id: string) => shortfall.missing.find((m) => m.documents.includes(id))?.name ?? s.otherOption;
  const choices = [
    ...shortfall.missing.map((m, i) => ({ value: String(i), label: m.name })),
    { value: "other", label: s.otherOption },
  ];
  const done = shortfall.email_status === "sent" || shortfall.email_status === "by_hand";
  const emailTone = done ? "success" : shortfall.email_status === "failed" ? "danger" : "info";
  const emailIcon = done ? CircleCheck : shortfall.email_status === "failed" ? CircleAlert : Loader2;

  return (
<section className={`mb-6 space-y-3 rounded-2xl border p-4 ${open ? "border-warning bg-warning-soft/60" : ""}`}>
      <AutoRefresh active={shortfall.email_status === "queued"} label={s.emailStatus.queued} maxMinutes={5} />
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div className="min-w-0 space-y-1.5">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="grid size-7 place-items-center rounded-md border border-warning/50 text-warning">
              <FileWarning className="size-4" aria-hidden />
            </span>
            <h2 className="font-semibold">{s.panelTitle}</h2>
            <Pill tone={emailTone} Icon={emailIcon} label={s.emailStatus[shortfall.email_status]}
              className={shortfall.email_status === "queued" ? "[&_svg]:animate-spin" : undefined} />
            {!open && <Pill tone="success" Icon={ShieldCheck} label={fill(s.resolved, { date: day(shortfall.resolved_at!, locale) })} />}
          </div>
          <p className="text-sm text-muted-foreground">
            {[shortfall.email, shortfall.reply_by && fill(s.replyByOn, { date: day(shortfall.reply_by, locale) })].filter(Boolean).join(" · ")}
          </p>
          {editable && (
            <p className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
              <span className="inline-flex items-center gap-1.5"><Info className="size-3.5" aria-hidden />{s.hintChoose}</span>
              <span className="inline-flex items-center gap-1.5"><Info className="size-3.5" aria-hidden />{s.hintNoAi}</span>
            </p>
          )}
        </div>
        {editable && (
          <div className="flex flex-wrap items-start gap-2">
            <DocumentUploader tenderId={fields.tender_id} bidId={fields.bid_id} shortfall compact docTypes={choices}
              labels={{ ...dict.upload, docType: s.documentFor, hint: s.uploadHint }} />
            <ActionButton action={verifyShortfall} fields={fields} label={s.verify} size="sm"
              icon={<ShieldCheck className="size-4" aria-hidden />} confirm={s.verifyConfirm} errors={dict.actionErrors} />
          </div>
        )}
      </div>

      {canEdit && <LetterDownloads tenderId={fields.tender_id} bidId={fields.bid_id} labels={s} />}

      {shortfall.email_status === "failed" && (
        <div className="flex flex-wrap items-center gap-3 rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
          <span className="flex-1">{shortfall.email_error}</span>
          {editable && (
            <ActionButton action={resendShortfall} fields={fields} label={s.resend} size="sm" variant="outline"
              icon={<RotateCw className="size-4" aria-hidden />} errors={dict.actionErrors} />
          )}
        </div>
      )}

      {!editable && (
        <p className="text-sm">
          {shortfall.missing.map((m, i) => (
            <span key={i} className={`mr-3 inline-block ${open ? "" : m.received ? "text-success" : "text-danger"}`}>
              {i + 1}. {m.name}{!open && ` (${m.received ? s.received : s.notReceived})`}
            </span>
          ))}
        </p>
      )}

      {shortfall.documents.length > 0 && (
        <ul className="divide-y rounded-lg border text-sm">
          {shortfall.documents.map((doc) => (
            <li key={doc.id} className="flex flex-wrap items-center gap-3 px-3 py-1.5">
              <a href={`/api/documents/${doc.id}/download?view=1`} target="_blank" rel="noopener"
                className="min-w-0 flex-1 truncate font-medium text-primary hover:underline">
                {doc.original_filename}
              </a>
              <span className="text-muted-foreground">{forFile(doc.id)}</span>
              {editable && (
                <ActionButton action={deleteBidDocument} fields={{ ...fields, document_id: doc.id }} label={dict.flow.deleteFile}
                  icon={<Trash2 className="size-4" aria-hidden />} confirm={fill(dict.flow.deleteConfirm, { file: doc.original_filename })} danger
                  variant="ghost" size="sm" className="text-danger" errors={dict.actionErrors} />
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
