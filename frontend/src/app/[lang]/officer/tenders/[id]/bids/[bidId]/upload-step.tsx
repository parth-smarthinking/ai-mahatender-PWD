import { ArrowRight, CircleAlert, CircleCheck, Loader2, Sparkles, Trash2 } from "lucide-react";

import { ActionButton } from "@/components/action-button";
import { Pill } from "@/components/status-badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DocTypeSelect } from "@/components/verification/doc-type-select";
import { FileDrop } from "@/components/verification/file-drop";
import { LiveChecklist } from "@/components/verification/live-checklist";
import { MergedFile } from "@/components/verification/merged-file";
import type { getDictionary } from "@/i18n/dictionaries";
import { deleteBidDocument, identifyBid, openChecklist } from "@/lib/evaluation-actions";
import { MERGED_FILE, TECHNICAL_DOC_TYPES, type BidProgress } from "@/lib/evaluation-api";
import { fill } from "@/lib/format";
import { pageList } from "@/lib/page-list";
import { documentIsPending, findingParts, hasExtraction, type DocumentWithAi } from "@/lib/tenders-api";

const UNSURE = 0.6; // below this the AI's guess of the document type is worth a look

/** Step 1: all of the bidder's files, each with its state and its type. */
export function UploadStep({
  dict,
  fields,
  documents,
  progress,
  canEdit,
  needsId,
  canContinue,
  bidderAi,
  canDelete,
}: {
  dict: Awaited<ReturnType<typeof getDictionary>>;
  fields: { locale: string; tender_id: string; bid_id: string };
  documents: DocumentWithAi[];
  progress: BidProgress;
  canEdit: boolean;
  needsId: boolean;
  canContinue: boolean;
  bidderAi: boolean;
  canDelete: boolean; // not once the result is final
}) {
  const f = dict.flow;
  const pending = documents.some(documentIsPending);
  const finding = documents.some(findingParts);
  const uploads = documents.filter((doc) => !doc.part_of);
  const partsOf = (id: string) =>
    documents.filter((doc) => doc.part_of === id).sort((a, b) => (a.page_from ?? 0) - (b.page_from ?? 0) || (a.page_to ?? 0) - (b.page_to ?? 0));
  const typeName = (t: string | null) => (t ? (dict.docTypes[t as keyof typeof dict.docTypes] ?? t) : "");
  const pagesOf = (doc: DocumentWithAi) =>
    doc.page_from === doc.page_to ? fill(dict.decision.page, { n: doc.page_from ?? 1 }) : fill(f.merged.pages, { from: doc.page_from ?? 1, to: doc.page_to ?? 1 });
  // A document opens on its page with the words the AI read marked in yellow. A whole merged
  // file, or a file that has no pages to show (Excel), opens as it is.
  const viewer = (doc: DocumentWithAi) =>
    doc.doc_type && doc.doc_type !== MERGED_FILE && doc.status === "processed" && /^(application\/pdf|image\/)/.test(doc.content_type)
      ? `/${fields.locale}/officer/tenders/${fields.tender_id}/bids/${fields.bid_id}/documents/${doc.id}`
      : `/api/documents/${doc.id}/download?view=1`;
  const options = TECHNICAL_DOC_TYPES.map((type) => ({ value: type as string, label: dict.docTypes[type] }));
  // The AI finds the documents in a PDF by itself. If it could not, nobody can say one type for
  // a whole bid: the box below the file looks again, or takes the pages by hand.
  const notFound = (doc: DocumentWithAi) =>
    !doc.doc_type && doc.quality.parts_status === "failed" && doc.content_type === "application/pdf" && (doc.quality.pages ?? 1) > 1;
  const why = documents.length === 0 ? f.uploadFirst : pending ? f.waitForFiles : finding ? f.merged.identifying
    : uploads.some(notFound) ? f.merged.findFailed : f.chooseTypes;

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>{f.uploadTitle}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-5">
          {needsId && canEdit && (
            <ActionButton action={identifyBid} fields={fields} label={f.saveBidId} variant="outline" size="default" errors={dict.actionErrors}>
              <div className="mb-3 max-w-xs space-y-1">
                <Label htmlFor="existing-bid-id">{f.officialBidId}</Label>
                <Input name="official_bid_id" id="existing-bid-id" required maxLength={100} />
              </div>
            </ActionButton>
          )}
          {canEdit && <FileDrop tenderId={fields.tender_id} bidId={fields.bid_id} labels={f.drop} />}
          <LiveChecklist part="files" tenderId={fields.tender_id} bidId={fields.bid_id} first={progress} labels={f.live} docTypes={dict.docTypes} />
          {documents.length > 0 && (
            <ul className="divide-y rounded-2xl border">
              {uploads.map((doc) => {
                const busy = documentIsPending(doc);
                const merged = doc.doc_type === MERGED_FILE;
                const parts = partsOf(doc.id);
                const pages = doc.content_type === "application/pdf" ? (doc.quality.pages ?? 1) : 1;
                const titleOf = (part: DocumentWithAi) =>
                  doc.quality.found_parts?.find((p) => p.page_from === part.page_from && p.page_to === part.page_to)?.title ?? "";
                const leftOut = Array.from({ length: pages }, (_, i) => i + 1)
                  .filter((n) => !parts.some((part) => (part.page_from ?? 1) <= n && n <= (part.page_to ?? 1)));
                const unsure = hasExtraction(doc) && doc.extracted.doc_type === doc.doc_type
                  && doc.extracted.classification.confidence < UNSURE;
                return (
                  <li key={doc.id} className="space-y-3 p-3">
                    <div className="grid items-center gap-3 sm:grid-cols-[1fr_auto_18rem_auto]">
                    <a href={viewer(doc)} target="_blank" rel="noopener"
                      className="truncate font-medium text-primary hover:underline">
                      {doc.original_filename}
                    </a>
                    {busy ? (
                      <Pill tone="info" Icon={Loader2} label={f.state.checking} className="[&_svg]:animate-spin" />
                    ) : doc.status === "failed" ? (
                      <Pill tone="danger" Icon={CircleAlert}
                        label={doc.quality.problem === "password_protected" ? dict.docCheck.password : f.state.problem} />
                    ) : findingParts(doc) && !doc.doc_type ? (
                      <Pill tone="info" Icon={Loader2} label={f.merged.identifyingShort} className="[&_svg]:animate-spin" />
                    ) : notFound(doc) ? (
                      <Pill tone="danger" Icon={CircleAlert} label={f.state.problem} />
                    ) : !doc.doc_type || unsure ? (
                      <Pill tone="warning" Icon={CircleAlert} label={unsure ? f.state.checkType : f.state.chooseType} />
                    ) : (
                      <Pill tone="success" Icon={CircleCheck} label={f.state.ready} />
                    )}
                    {canEdit && !busy && !merged && !findingParts(doc) && !notFound(doc) && doc.status === "processed" ? (
                      <DocTypeSelect fields={{ ...fields, document_id: doc.id }} value={doc.doc_type} options={options}
                        labels={{ docType: dict.upload.docType, choose: f.state.chooseType }} errors={dict.actionErrors} />
                    ) : (
                      <span className="text-sm text-muted-foreground">
                        {typeName(doc.doc_type)}
                      </span>
                    )}
                    {canEdit && canDelete && (
                      <ActionButton
                        action={deleteBidDocument}
                        fields={{ ...fields, document_id: doc.id }}
                        label={f.deleteFile}
                        icon={<Trash2 className="size-4" aria-hidden />}
                        confirm={fill(parts.length > 0 ? f.deleteMergedConfirm : f.deleteConfirm, { file: doc.original_filename, n: parts.length })}
                        danger
                        variant="ghost"
                        size="sm"
                        className="text-danger"
                        errors={dict.actionErrors}
                      />
                    )}
                    </div>
                    {doc.quality.identified_by_ai && !busy && (
                      <p className="flex items-start gap-2 rounded-xl bg-info-soft p-3 text-sm text-info">
                        <Sparkles className="mt-0.5 size-4 shrink-0" aria-hidden />
                        {parts.length > 0 ? fill(f.merged.byAiMany, { n: parts.length }) : f.merged.byAiOne}
                      </p>
                    )}
                    {parts.length > 0 && (
                      <ul className="ml-4 space-y-1 border-l-2 pl-4">
                        {parts.map((part) => (
                          <li key={part.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[15px]">
                            <a href={viewer(part)} target="_blank" rel="noopener"
                              className="font-medium text-primary hover:underline">
                              {(part.doc_type === "technical_other" && titleOf(part)) || typeName(part.doc_type)}
                            </a>
                            <span className="text-muted-foreground">{pagesOf(part)}</span>
                            {documentIsPending(part) && <Pill tone="info" Icon={Loader2} label={f.state.checking} className="[&_svg]:animate-spin" />}
                            {part.ai === "done" && <CircleCheck className="size-4 text-success" role="img" aria-label={f.state.ready} />}
                            {part.status === "failed" && <Pill tone="danger" Icon={CircleAlert} label={f.state.problem} />}
                          </li>
                        ))}
                        {leftOut.length > 0 && (
                          <li className="text-sm text-muted-foreground">{fill(f.merged.leftOut, { list: pageList(leftOut) })}</li>
                        )}
                      </ul>
                    )}
                    {canEdit && !busy && doc.status === "processed" && pages > 1 && (
                      <MergedFile
                        // A new suggestion or new saved pages give a fresh form
                        key={[doc.quality.found_job, ...parts.map((part) => part.id)].join()}
                        fields={{ ...fields, document_id: doc.id }}
                        pages={pages}
                        saved={parts.map((part) => ({ type: part.doc_type ?? "", from: part.page_from ?? 1, to: part.page_to ?? 1, title: titleOf(part) }))}
                        found={(doc.quality.found_parts ?? []).map((p) => ({ type: p.doc_type, from: p.page_from, to: p.page_to, title: p.title }))}
                        unread={doc.quality.unread_pages ?? []}
                        finding={findingParts(doc)}
                        failed={doc.quality.parts_status === "failed"}
                        waiting={parts.some(documentIsPending)}
                        canFind={bidderAi}
                        options={options}
                        labels={f.merged}
                        errors={dict.actionErrors}
                      />
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </CardContent>
      </Card>
      {canEdit && (canContinue ? (
        <ActionButton action={openChecklist} fields={fields} label={f.continue}
          icon={<ArrowRight className="size-5" aria-hidden />} errors={dict.actionErrors} />
      ) : (
        <p role="status" className="text-[15px] text-muted-foreground">{why}</p>
      ))}
    </div>
  );
}
