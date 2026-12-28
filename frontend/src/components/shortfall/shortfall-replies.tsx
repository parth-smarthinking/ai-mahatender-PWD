import { BidAction, type ActionErrors } from "@/components/bid/bid-action";
import type { Dictionary } from "@/i18n/dictionaries";
import { deleteBidDocument } from "@/lib/evaluation-actions";
import { fill, formatDay } from "@/lib/format";
import { verifyShortfall } from "@/lib/shortfall-actions";
import type { Shortfall } from "@/lib/shortfall-api";
import { cn } from "@/lib/utils";

import { ItemUpload } from "./item-upload";

/** On the results page: each document asked for with its upload, the files that came, and the end. */
export function ShortfallReplies({
  fields,
  shortfall,
  titles,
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
  canEdit: boolean;
  texts: Dictionary["bidPage"]["shortfall"];
  words: Dictionary["shortfall"];
  upload: Dictionary["upload"];
  remove: { label: string; confirm: string };
  errors: ActionErrors;
}) {
  const open = shortfall.resolved_at === null;
  const editable = open && canEdit;
  const named = new Set(shortfall.missing.flatMap((m) => m.documents));
  const lines = [
    ...shortfall.missing.map((m, i) => ({ item: i as number | undefined, name: titles[i], reason: m.reason, received: m.received, files: shortfall.documents.filter((d) => m.documents.includes(d.id)) })),
    { item: undefined, name: s.otherOption, reason: "", received: false, files: shortfall.documents.filter((d) => !named.has(d.id)) },
  ];

  return (
    <section className="rg-section" aria-labelledby="shortfall-replies">
      <div className="bd-replyHead">
        <h2 id="shortfall-replies">{s.panelTitle}</h2>
        {!open && <span className="bd-muted">{fill(s.resolved, { date: formatDay(shortfall.resolved_at ?? "") })}</span>}
        {editable && <BidAction action={verifyShortfall} fields={fields} label={t.verify} confirm={s.verifyConfirm} buttonClass="rg-btn bd-mini" errors={errors} />}
      </div>
      {lines.filter((line) => line.item !== undefined || editable || line.files.length > 0).map((line, i) => (
        <div key={i} className="bd-reply bd-replyLow">
          <span className="line-clamp-2 min-w-0 flex-1 break-words sm:line-clamp-1" title={[line.name, line.reason].filter(Boolean).join(" — ")}>
            <b>{line.name}</b>
            {line.reason && <span className="bd-muted"> — {line.reason}</span>}
          </span>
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
    </section>
  );
}
