import { notFound } from "next/navigation";

import { DocViewer } from "@/components/bid/doc-viewer";
import type { PageMark } from "@/components/bid/page-sheet";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getBidEvaluation } from "@/lib/evaluation-api";
import { fill } from "@/lib/format";
import { getDocument } from "@/lib/tenders-api";

import "@/components/bid/bid.css";

type Props = PageProps<"/[lang]/officer/tenders/[id]/view/[docId]">;

export async function generateMetadata({ params }: Props) {
  return { title: (await getDocument((await params).docId))?.original_filename ?? "Document" };
}

/** "0.1,0.2,0.3,0.4": left, top, right, bottom as shares of the page. */
function boxFrom(text: string | string[] | undefined): PageMark["boxes"] | undefined {
  const [left, top, right, bottom, ...more] = String(text ?? "").split(",").map(Number);
  const fits = [left, top, right, bottom].every((n) => n >= 0 && n <= 1) && left < right && top < bottom;
  return fits && more.length === 0 ? [[left, top, right, bottom]] : undefined;
}

/** One page of a tender's or bidder's file (?page=), with the matched words (?words=, ?value=)
 *  or one place (?box=) in yellow. */
export default async function ViewPage({ params, searchParams }: Props) {
  const [{ id, docId }, query, dict, locale] = await Promise.all([params, searchParams, getDictionary(), getLocale()]);
  const doc = await getDocument(docId);
  if (!doc) notFound();
  const bid = doc.bid_id ? await getBidEvaluation(id, doc.bid_id) : undefined;
  const t = dict.bidPage.viewer;
  const total = doc.quality.pages ?? 1;
  const page = Math.min(Math.max(1, Math.trunc(Number(query.page)) || 1), Math.max(1, total));
  const words = [query.words ?? []].flat();
  const values = [query.value ?? []].flat();
  const type = doc.doc_type ? (dict.docTypes[doc.doc_type as keyof typeof dict.docTypes] ?? doc.doc_type) : null;
  const base = `/${locale}/officer/tenders/${id}`;
  return (
    <DocViewer
      key={`${page} ${words.join(" ")} ${values.join(" ")} ${query.box}`}
      documentId={doc.id}
      filename={doc.original_filename}
      info={[type, bid?.company, total === 1 ? t.onePage : fill(t.pageCount, { n: total }), doc.quality.needs_ocr && t.scanned].filter(Boolean).join(" · ")}
      back={doc.bid_id ? { href: `${base}/bids/${doc.bid_id}`, label: bid && bid.results.length > 0 ? t.backToResults : dict.flow.viewer.back } : { href: base, label: dict.flow.viewer.backToTender }}
      pages={Array.from({ length: total }, (_, i) => i + 1)}
      total={total}
      firstPage={page}
      type={
        <label className="bd-field">
          {t.type}
          <select suppressHydrationWarning disabled className="bd-typeSelect"><option>{type ?? "–"}</option></select>
        </label>
      }
      matched={{ words, values }}
      boxes={boxFrom(query.box)}
      fields={{}}
      texts={t}
      board={dict.flow.board}
      viewer={dict.flow.viewer}
      errors={dict.actionErrors}
    />
  );
}
