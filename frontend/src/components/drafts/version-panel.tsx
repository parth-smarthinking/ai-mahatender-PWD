import Link from "next/link";
import type { ReactNode } from "react";

import type { Dictionary } from "@/i18n/dictionaries";
import type { Locale } from "@/i18n/config";
import { DOC_KEYS, type DocKey, type Version } from "@/lib/drafts-api";
import { fill } from "@/lib/format";
import { cn } from "@/lib/utils";

import { ApproveForm } from "./approve-form";
import { when } from "./draft-meta";
import { DraftIcon } from "./icons";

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
  dict,
}: {
  locale: Locale;
  draftId: string;
  version: Version;
  doc: DocKey;
  base: string; // the draft page URL, for the links of the documents
  dict: Dictionary;
}) {
  const d = dict.drafts;
  const n = version.number;
  const fileUrl = (kind: "preview" | "download", key: DocKey) => `/api/drafts/${draftId}/versions/${n}/${kind}/${key}`;
  const inserted = version.inserted[doc] ?? [];
  const checks = [...version.checks].sort((a, b) => Number(a.ok) - Number(b.ok)); // failed first
  const checkNames: Record<string, string> = d.checkNames;

  return (
    <section aria-label={fill(d.version, { n })} className="dr-version">
      {version.approved_at && (
        <Decision title={d.approvedTitle} text={fill(d.approvedOn, { date: when(version.approved_at) })}>
          <div className="flex flex-wrap gap-2.5">
            {DOC_KEYS.filter((key) => version.downloads.includes(key)).map((key) => (
              <a key={key} href={fileUrl("download", key)} className="pk-btn2">
                <DraftIcon name="download" /> {d.download[key]}
              </a>
            ))}
          </div>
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
        {version.previews.includes(doc) ? (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2 text-[0.78125rem] text-muted-foreground">
              <span>{d.previewNote}</span>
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
            <p>{d.boqNote}</p>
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

        <section aria-labelledby="checks">
          <h2 id="checks" className="text-[0.9375rem] font-bold tracking-normal">
            {d.checksTitle}
          </h2>
          <ul className="mt-1.5">
            {checks.map((c, i) => (
              <li key={i} className="dr-check">
                <span role="img" aria-label={c.ok ? d.checkOk : d.checkFailed} className={c.ok ? "text-[#1e7b45]" : "text-danger"}>
                  <DraftIcon name={c.ok ? "ok" : "failed"} size={1.125} />
                </span>
                <span className="min-w-0 break-words">
                  {checkNames[c.check] ?? c.check} · <span className="text-muted-foreground">{d.checkDoc[c.document]}</span>
                  {c.detail && <span className="block text-danger">{c.detail}</span>}
                </span>
              </li>
            ))}
          </ul>
        </section>

        {version.approved_at ? null : version.current ? (
          <Decision title={d.approveTitle} text={d.approveHint}>
            <ApproveForm
              key={n}
              locale={locale}
              draftId={draftId}
              version={n}
              labels={{ approveCheck: d.approveCheck, approve: fill(d.approve, { n }) }}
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
