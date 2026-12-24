import { ExternalLink } from "lucide-react";
import { notFound } from "next/navigation";

import { IdTag, PageHeader } from "@/components/page-header";
import { MarkedPage } from "@/components/verification/marked-page";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { fill } from "@/lib/format";
import { getDocument } from "@/lib/tenders-api";

type Props = PageProps<"/[lang]/officer/tenders/[id]/view/[docId]">;

export async function generateMetadata({ params }: Props) {
  return { title: (await getDocument((await params).docId))?.original_filename ?? "Document" };
}

/** One page of a tender's or bidder's file (?page=), with the matched words (?words=, ?value=) in yellow. */
export default async function ViewPage({ params, searchParams }: Props) {
  const [{ id, docId }, query, dict, locale] = await Promise.all([params, searchParams, getDictionary(), getLocale()]);
  const doc = await getDocument(docId);
  if (!doc) notFound();
  const page = Math.max(1, Math.trunc(Number(query.page)) || 1);
  const words = [query.words ?? []].flat();
  const values = [query.value ?? []].flat();
  const wanted = words.length > 0 ? words : values;
  const v = dict.flow.viewer;
  const b = dict.flow.board;
  return (
    <>
      <PageHeader
        back={{ href: `/${locale}/officer/tenders/${id}`, label: v.backToTender }}
        eyebrow={<IdTag>{fill(dict.decision.page, { n: page })}</IdTag>}
        title={doc.original_filename}
        actions={
          <a href={`/api/documents/${doc.id}/download?view=1#page=${page}`} target="_blank" rel="noopener"
            className="inline-flex items-center gap-1 text-sm text-primary underline">
            <ExternalLink className="size-4" aria-hidden />{v.original}
          </a>
        }
      />
      <div className="space-y-4">
        {wanted.length > 0 && (
          <section className="space-y-2 rounded-2xl border bg-card p-4">
            <h2 className="text-sm font-medium text-muted-foreground">{v.lookingFor}</h2>
            <ul className="space-y-1.5">
              {wanted.map((text, i) => (
                <li key={i} className="text-[15px] break-words"><mark className="rounded-sm bg-yellow-200 px-1 text-foreground">{text}</mark></li>
              ))}
            </ul>
          </section>
        )}
        <MarkedPage key={`${page} ${words.join(" ")} ${values.join(" ")}`} documentId={doc.id} page={page} words={words} values={values} labels={v}
          pageLabels={{ page: b.bidderPage, previous: b.previous, next: b.next, larger: b.larger, smaller: b.smaller, failed: b.pageFailed }} />
      </div>
    </>
  );
}
