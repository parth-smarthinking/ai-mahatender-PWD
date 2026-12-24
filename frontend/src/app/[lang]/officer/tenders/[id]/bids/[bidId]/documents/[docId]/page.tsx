import { ExternalLink } from "lucide-react";
import { notFound } from "next/navigation";

import { ValueView } from "@/components/ai-extraction";
import { IdTag, PageHeader } from "@/components/page-header";
import { DocumentViewer, type ReadDetail } from "@/components/verification/document-viewer";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { fill } from "@/lib/format";
import { hasExtraction, listDocuments } from "@/lib/tenders-api";

type Props = PageProps<"/[lang]/officer/tenders/[id]/bids/[bidId]/documents/[docId]">;

async function load(params: Props["params"]) {
  const [{ id, bidId, docId }, dict] = await Promise.all([params, getDictionary()]);
  const documents = await listDocuments(id, bidId);
  const doc = documents.find((d) => d.id === docId);
  if (!doc) return undefined;
  const type = doc.doc_type ? (dict.docTypes[doc.doc_type as keyof typeof dict.docTypes] ?? doc.doc_type) : doc.original_filename;
  return { id, bidId, dict, doc, type, file: documents.find((d) => d.id === doc.part_of) ?? doc };
}

export async function generateMetadata({ params }: Props) {
  return { title: (await load(params))?.type ?? "Document" };
}

/** One document of a bidder, opened from the upload step in its own tab. */
export default async function DocumentPage({ params }: Props) {
  const [found, locale] = await Promise.all([load(params), getLocale()]);
  if (!found) notFound();
  const { id, bidId, dict, doc, type, file } = found;
  const v = dict.flow.viewer;
  const b = dict.flow.board;
  const from = doc.page_from ?? 1;
  const to = doc.page_to ?? from;
  const names: Record<string, string> = dict.fieldNames;
  const title = file.quality.found_parts?.find((p) => p.page_from === from)?.title || type;
  const read = hasExtraction(doc) ? doc.extracted : null;
  const details: ReadDetail[] = [
    { name: "title", label: v.documentName, value: title, page: from, check: false },
    ...Object.entries(read?.fields ?? {})
      .filter(([, f]) => f.value !== null && f.value !== "" && f.page)
      .map(([name, f]) => ({
        name,
        label: names[name] ?? name,
        value: <ValueView name={name} value={f.value} locale={locale} fieldNames={names} notFound={dict.aiDoc.notFound} />,
        page: f.page ?? from,
        note: f.corrected_from !== undefined && (
          <>{v.corrected} <ValueView name={name} value={f.corrected_from} locale={locale} fieldNames={names} notFound={dict.aiDoc.notFound} /></>
        ),
        check: read?.low_confidence_fields.includes(name) ?? false,
      })),
  ];
  return (
    <>
      <PageHeader
        back={{ href: `/${locale}/officer/tenders/${id}/bids/${bidId}?step=upload`, label: v.back }}
        eyebrow={<IdTag>{to > from ? fill(dict.flow.merged.pages, { from, to }) : fill(dict.decision.page, { n: from })}</IdTag>}
        title={type}
        description={file.original_filename}
        actions={
          <a href={`/api/documents/${doc.id}/download?view=1#page=${from}`} target="_blank" rel="noopener"
            className="inline-flex items-center gap-1 text-sm text-primary underline">
            <ExternalLink className="size-4" aria-hidden />{v.original}
          </a>
        }
      />
      <DocumentViewer documentId={doc.id} firstPage={from} details={details} labels={v}
        pageLabels={{ page: b.bidderPage, previous: b.previous, next: b.next, larger: b.larger, smaller: b.smaller, failed: b.pageFailed }} />
    </>
  );
}
