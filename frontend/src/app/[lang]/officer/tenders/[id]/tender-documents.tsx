import Link from "next/link";

import { ActionButton } from "@/components/action-button";
import { AutoRefresh } from "@/components/auto-refresh";
import { DocumentUploader } from "@/components/document-uploader";
import { RegisterSection, Tag, type TagColour } from "@/components/register";
import { TenderHeader } from "@/components/tender-header";
import type { Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { publishTender } from "@/lib/evaluation-actions";
import { fill, formatDay } from "@/lib/format";
import { documentIsPending, listDocuments, type DocumentWithAi, type TenderView } from "@/lib/tenders-api";

const TYPES = ["nit", "dtp", "corrigendum", "boq", "other"] as const;

function stateOf(doc: DocumentWithAi): { name: "checking" | "reading" | "read" | "stored" | "problem"; colour: TagColour } {
  if (doc.status === "failed" || doc.quality.problem || doc.ai === "failed") return { name: "problem", colour: "red" };
  if (doc.ai === "checking") return { name: "checking", colour: "amber" };
  if (doc.ai === "queued" || doc.ai === "reading") return { name: "reading", colour: "amber" };
  return doc.ai === "done" ? { name: "read", colour: "green" } : { name: "stored", colour: "grey" };
}

/** The tender's own papers: notice, DTP, corrigenda, BOQ. Each opens in the page viewer. */
export async function TenderDocuments({ tender, locale, canEdit }: { tender: TenderView; locale: Locale; canEdit: boolean }) {
  const [dict, all] = await Promise.all([getDictionary(), listDocuments(tender.id)]);
  const t = dict.tenderDocs;
  const documents = all.filter((doc) => !doc.bid_id && !doc.part_of);
  const pending = documents.filter(documentIsPending).length;
  const typeName = (type: string | null) => (type && type in dict.docTypes ? dict.docTypes[type as keyof typeof dict.docTypes] : dict.docTypes.other);
  // Pages can be shown for a PDF or a picture; an Excel file is downloaded
  const href = (doc: DocumentWithAi) =>
    /^(application\/pdf|image\/)/.test(doc.content_type) ? `/${locale}/officer/tenders/${tender.id}/view/${doc.id}` : `/api/documents/${doc.id}/download`;

  return (
    <>
      <TenderHeader tender={tender} locale={locale} active="documents" />
      <div className="mt-5 flex flex-col gap-4">
        <AutoRefresh active={pending > 0} label={fill(dict.aiDoc.autoRefresh, { n: pending })} />
        <RegisterSection
          id="tender-documents"
          title={t.title}
          end={
            canEdit && tender.status === "draft" ? (
              <ActionButton action={publishTender} fields={{ locale, tender_id: tender.id }} label={t.publish} confirm={dict.tenderDetail.publishConfirm}
                errors={dict.actionErrors} look="rg-btn2 rg-small bg-transparent" />
            ) : undefined
          }
        >
          <div className="overflow-x-auto">
            <table className="rg-table min-w-[40rem]">
              <thead>
                <tr>
                  <th scope="col">{t.columns.file}</th>
                  <th scope="col" className="w-[22%]">{t.columns.type}</th>
                  <th scope="col" className="w-[8%]">{t.columns.pages}</th>
                  <th scope="col" className="w-[16%]">{t.columns.state}</th>
                  <th scope="col" className="w-[14%]">{t.columns.added}</th>
                </tr>
              </thead>
              <tbody>
                {documents.length === 0 && (
                  <tr>
                    <td colSpan={5}>{t.none}</td>
                  </tr>
                )}
                {documents.map((doc) => {
                  const state = stateOf(doc);
                  return (
                    <tr key={doc.id}>
                      <td className="[overflow-wrap:anywhere]">
                        <Link href={href(doc)} prefetch={false} className="rg-link font-semibold">
                          {doc.original_filename}
                        </Link>
                      </td>
                      <td>{typeName(doc.doc_type)}</td>
                      <td>{doc.quality.pages ?? "—"}</td>
                      <td>
                        <Tag colour={state.colour}>{t.states[state.name]}</Tag>
                      </td>
                      <td>{formatDay(doc.created_at)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {canEdit && (
            <div className="flex flex-col gap-2.5 border-t px-4 py-3.5">
              <h3 className="text-[0.8125rem] font-bold tracking-normal">{t.add}</h3>
              <DocumentUploader tenderId={tender.id} docTypes={TYPES.map((value) => ({ value, label: typeName(value) }))} labels={dict.upload} />
            </div>
          )}
        </RegisterSection>
      </div>
    </>
  );
}
