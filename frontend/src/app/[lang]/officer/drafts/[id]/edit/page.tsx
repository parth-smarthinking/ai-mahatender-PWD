import Link from "next/link";
import { notFound, redirect } from "next/navigation";

import { loadDraft } from "@/components/drafts/load-draft";
import { WordEditor } from "@/components/drafts/word-editor";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getDraftVersion, type DocKey } from "@/lib/drafts-api";
import { fill } from "@/lib/format";

import "@/components/drafts/drafts.css";

export async function generateMetadata() {
  return { title: (await getDictionary()).drafts.word.title };
}

/**
 * The Word files of a version (?v=, ?doc=dtp|notice) in the Word editor, before the PDF is made.
 * The officer changes what they want; "Make the PDF" then leads back to the version, with its
 * preview, the list of changes and the approval.
 */
export default async function EditWordPage({ params, searchParams }: PageProps<"/[lang]/officer/drafts/[id]/edit">) {
  const [{ id }, dict, locale, query] = await Promise.all([params, getDictionary(), getLocale(), searchParams]);
  await loadDraft(id, locale); // not found, or not for this officer
  const n = Number(query.v);
  const version = Number.isInteger(n) && n > 0 ? await getDraftVersion(id, n) : undefined;
  if (!version) notFound();
  const base = `/${locale}/officer/drafts/${id}`;
  if (!version.word?.editable) redirect(`${base}?v=${n}`); // approved, older than the form, or made without this step
  const w = dict.drafts.word;
  const doc: DocKey = query.doc === "notice" ? "notice" : "dtp";

  return (
    <div className="dr-page">
      <section aria-labelledby="word" className="pk-card flex flex-col gap-3 p-[1.125rem]">
        <WordEditor
          key={doc}
          locale={locale}
          draftId={id}
          version={n}
          doc={doc}
          labels={{ ...w, frame: `${dict.drafts.doc[doc]} · ${fill(dict.drafts.version, { n })}` }}
          errors={dict.actionErrors}
          title={
            <div className="flex min-w-0 flex-1 items-center gap-3">
              <Link href={`${base}?v=${n}`} aria-label={w.back} title={w.back} className="pk-btn2">
                ←
              </Link>
              <div className="min-w-0">
                <h1 id="word" className="dr-tileTitle">{fill(w.heading, { n })}</h1>
                <p className="text-[0.78125rem] text-muted-foreground">{w.hint}</p>
              </div>
            </div>
          }
          tabs={
            <nav aria-label={dict.drafts.docsTitle} className="flex gap-2">
              {version.word.documents.map((key) => (
                <Link key={key} href={`${base}/edit?v=${n}&doc=${key}`} aria-current={key === doc ? "page" : undefined} className={key === doc ? "pk-btn" : "pk-btn2"}>
                  {dict.drafts.doc[key]}
                </Link>
              ))}
            </nav>
          }
        />
      </section>
    </div>
  );
}
