import Link from "next/link";
import type { ReactNode } from "react";

import type { Dictionary } from "@/i18n/dictionaries";
import type { Locale } from "@/i18n/config";
import { DOC_KEYS, type DocKey, type Version } from "@/lib/drafts-api";
import { fill } from "@/lib/format";
import { cn } from "@/lib/utils";

import { ApproveForm } from "./approve-form";
import { CheckList } from "./check-list";
import { CheckUpload } from "./check-upload";
import { when } from "./draft-meta";
import { DraftIcon } from "./icons";
import { WordChanges } from "./word-changes";

/** "Rs. 32,40,000/-", "19", "05.01.2027": read digit by digit, so in the mono face. */
const isFigure = (text: string) => /^(Rs\.?\s*)?[\d.,/:\- ]+$/.test(text);

/**
 * One generated version: the documents (DTP, notice, BOQ) with the preview, which value went
 * where, the automatic checks, then Approve. Once approved, the final files come first.
 */
export function VersionPanel({
  locale,
  draftId,
  version,
  doc,
  base,
  word,
  dict,
}: {
  locale: Locale;
  draftId: string;
  version: Version;
  doc: DocKey;
  base: string; // the draft page URL, for the links of the documents
  word: boolean; // a draft with a setup: its documents are made as Word files, and as PDF from them
  dict: Dictionary;
}) {
  const d = dict.drafts;
  const n = version.number;
  const fileUrl = (kind: "preview" | "download", key: DocKey) => `/api/drafts/${draftId}/versions/${n}/${kind}/${key}`;
  const inserted = version.inserted[doc] ?? [];
  const files = DOC_KEYS.filter((key) => version.downloads.includes(key)).flatMap((key) =>
    word && key !== "boq"
      ? [
          { href: `${fileUrl("download", key)}?format=docx`, label: d.downloadWord[key] },
          { href: `${fileUrl("download", key)}?format=pdf`, label: d.download[key] },
        ]
      : [{ href: fileUrl("download", key), label: d.download[key] }],
  );

  return (
    <section aria-label={fill(d.version, { n })} className="dr-version">
      {version.approved_at && (
        <Decision title={d.approvedTitle} text={fill(d.approvedOn, { date: when(version.approved_at) })}>
          <div className="flex flex-wrap gap-2.5">
            {files.map((f) => (
              <a key={f.href} href={f.href} className="pk-btn2">
                <DraftIcon name="download" /> {f.label}
              </a>
            ))}
          </div>
          {word && !version.word && <CheckUpload locale={locale} draftId={draftId} labels={d.checkUpload} checkLabels={d} errors={dict.actionErrors} />}
        </Decision>
      )}
      <div className="flex min-w-0 flex-col gap-4">
        {/* Links (?doc=), so each preview has its own address */}
        <nav aria-label={d.docsTitle} className="flex flex-wrap items-end gap-3.5">
          {DOC_KEYS.map((key) => (
            <Link key={key} href={`${base}?v=${n}&doc=${key}`} scroll={false} aria-current={key === doc ? "page" : undefined} className="dr-thumb">
              <span aria-hidden>{key}</span>
              <i />
              <i className={key === "boq" ? undefined : "w-[70%]"} />
              <i className={key === "boq" ? "w-[60%]" : undefined} />
              {key === "dtp" && <i className="w-1/2" />}
              <b>{d.doc[key]}</b>
            </Link>
          ))}
        </nav>
        {version.word?.editable && (
          <div className="flex flex-wrap items-center justify-between gap-3 text-[0.8125rem]">
            <span>{version.word.pdf_ready ? d.word.ready : version.previews.length > 0 ? d.word.outdated : d.word.waiting}</span>
            <Link href={`${base}/edit?v=${n}&doc=${doc === "notice" ? "notice" : "dtp"}`} className={version.word.pdf_ready ? "pk-btn2" : "pk-btn"}>
              <DraftIcon name="pencil" /> {d.word.open}
            </Link>
          </div>
        )}
        {version.previews.includes(doc) ? (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2 text-[0.78125rem] text-muted-foreground">
              <span>
                {d.previewNote}
                {word && ` ${d.previewYellow}`}
              </span>
              <a href={fileUrl("preview", doc)} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 font-semibold text-primary underline">
                {d.openPreview} <DraftIcon name="newTab" size={0.875} />
              </a>
            </div>
            <div className="dr-desk">
              <iframe
                key={`${n}-${doc}`}
                src={`${fileUrl("preview", doc)}#navpanes=0&view=FitH`} // PDF open options: no side panel, as wide as the frame; the toolbar has print and download
                title={`${d.doc[doc]} · ${fill(d.version, { n })}`}
              />
            </div>
          </>
        ) : (
          <div className="dr-desk">
            <p>{doc === "boq" || !version.word ? d.boqNote : d.word.noPdf}</p>
          </div>
        )}
      </div>

      <div className="flex min-w-0 flex-col gap-4">
        <section aria-labelledby="inserted">
          <h2 id="inserted" className="text-[0.9375rem] font-bold tracking-normal">
            {d.insertedTitle} · {d.doc[doc]}
          </h2>
          <p className="mt-0.5 text-[0.78125rem] text-muted-foreground">{d.insertedHint}</p>
          <div className="mt-2.5 max-h-96 overflow-auto rounded-[0.75rem] border border-border" tabIndex={0} role="region" aria-labelledby="inserted">
            <table className="pk-table">
              <thead className="sticky top-0">
                <tr>
                  <th scope="col" className={doc === "boq" ? "whitespace-nowrap" : "w-[5.125rem]"}>{doc === "boq" ? d.cell : d.page}</th>
                  <th scope="col">{d.field}</th>
                  <th scope="col">{d.inserted}</th>
                </tr>
              </thead>
              <tbody>
                {inserted.map((item, i) => (
                  <tr key={i}>
                    <td className="font-mono whitespace-nowrap">{item.cell ? fill(d.row, { r: item.cell[0] + 1, c: item.cell[1] + 1 }) : item.page}</td>
                    <td>{item.label}</td>
                    <td className={cn("break-words", isFigure(item.text) ? "font-mono" : "text-[#4a4844]")}>{item.text}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {version.word && version.word.pdf_ready && version.word.changes.length > 0 && <WordChanges changes={version.word.changes} d={d} />}

        <section aria-labelledby="checks">
          <h2 id="checks" className="text-[0.9375rem] font-bold tracking-normal">
            {d.checksTitle}
          </h2>
          <CheckList checks={version.checks} labels={word ? d : { ...d, checkHints: {} }} />
        </section>

        {version.approved_at ? null : version.word && version.current && !version.word.pdf_ready ? null : version.current ? (
          <Decision title={d.approveTitle} text={d.approveHint}>
            <ApproveForm
              key={n}
              locale={locale}
              draftId={draftId}
              version={n}
              labels={{ approveCheck: d.approveCheck, approve: fill(d.approve, { n }), acceptChanges: d.word.accept }}
              changed={!!version.word?.changes.length}
              errors={dict.actionErrors}
            />
          </Decision>
        ) : (
          <p className="pk-note pk-note-warn">
            <DraftIcon name="warning" /> {d.notCurrent}
          </p>
        )}
      </div>
    </section>
  );
}

/** The gold box: approve this version, or its final files once it is approved. */
function Decision({ title, text, children }: { title: string; text: string; children: ReactNode }) {
  return (
    <section aria-labelledby="decision" className="dr-decision">
      <div className="flex items-center gap-3">
        <span className="pk-icon pk-icon-gold">
          <DraftIcon name="shield" />
        </span>
        <div>
          <h2 id="decision" className="text-[1rem] font-bold tracking-normal">{title}</h2>
          <p className="text-[0.78125rem] text-muted-foreground">{text}</p>
        </div>
      </div>
      {children}
    </section>
  );
}
