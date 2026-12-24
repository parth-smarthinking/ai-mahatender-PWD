import { CheckCircle2, Download, ExternalLink, XCircle } from "lucide-react";
import Link from "next/link";

import { Pill } from "@/components/status-badge";
import type { Locale } from "@/i18n/config";
import type { DocKey, Version } from "@/lib/drafts-api";
import type { ActionState } from "@/lib/evaluation-actions";
import { fill, formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

import { ApproveForm } from "./approve-form";

export interface VersionLabels {
  version: string;
  current: string;
  approvedOn: string;
  doc: Record<DocKey, string>;
  previewNote: string;
  openPreview: string;
  boqNote: string;
  insertedTitle: string;
  insertedHint: string;
  page: string;
  cell: string;
  row: string;
  field: string;
  inserted: string;
  checksTitle: string;
  checkNames: Record<string, string>;
  checkDoc: Record<string, string>;
  approveTitle: string;
  approveCheck: string;
  approve: string;
  approveHint: string;
  notCurrent: string;
  approvedTitle: string;
  downloads: string;
  download: Record<DocKey, string>;
}

/**
 * One generated version: the documents (DTP / Notice / BOQ as tabs), which value went where,
 * the automatic checks, then Approve, and after approval the final files.
 */
export function VersionPanel({
  locale,
  draftId,
  version,
  doc,
  base,
  labels,
  errors,
}: {
  locale: Locale;
  draftId: string;
  version: Version;
  doc: DocKey;
  base: string; // the draft page URL, for the tab links
  labels: VersionLabels;
  errors: Record<NonNullable<ActionState["error"]>, string>;
}) {
  const n = version.number;
  const fileUrl = (kind: "preview" | "download", d: DocKey) => `/api/drafts/${draftId}/versions/${n}/${kind}/${d}`;
  const inserted = version.inserted[doc] ?? [];
  const checks = [...version.checks].sort((a, b) => Number(a.ok) - Number(b.ok)); // failed first

  return (
    <div className="space-y-6">
      {/* Document tabs: links (?doc=), so each preview has its own URL */}
      {/* The three documents as sheet thumbnails tilted on the desk; hover lifts one, the open
          one stands up with a vermilion edge. Links (?doc=), so each preview has its own URL. */}
      <nav aria-label={fill(labels.version, { n })} className="flex justify-center gap-4 [perspective:900px] sm:gap-6">
        {(["dtp", "notice", "boq"] as DocKey[]).map((d) => {
          const on = d === doc;
          return (
            <Link
              key={d}
              href={`${base}?v=${n}&doc=${d}`}
              scroll={false}
              aria-current={on ? "page" : undefined}
              className={cn(
                "group relative flex aspect-[1/1.3] w-full max-w-[124px] flex-col rounded-[2px] border bg-card p-2.5 text-left",
                "transition-[transform,box-shadow] duration-200 ease-out [transform-origin:50%_100%]",
                on
                  ? "border-t-[3px] border-t-brand-accent shadow-lift [transform:rotateX(0deg)_translateY(-4px)]"
                  : "shadow-paper [transform:rotateX(22deg)] hover:shadow-lift hover:[transform:rotateX(6deg)_translateY(-6px)] focus-visible:[transform:rotateX(6deg)_translateY(-6px)]",
              )}
            >
              <span className="text-[10px] tracking-[0.12em] text-primary uppercase font-bold">{d}</span>
              <span className="ruled mt-2 flex-1 opacity-70" aria-hidden />
              <span className={cn("mt-1 text-[13px] leading-tight font-medium", on ? "text-foreground" : "text-muted-foreground")}>
                {labels.doc[d]}
              </span>
            </Link>
          );
        })}
      </nav>

      {version.previews.includes(doc) ? (
        <div className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-muted-foreground">
            <span>{labels.previewNote}</span>
            <a href={fileUrl("preview", doc)} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-medium text-primary">
              <ExternalLink className="size-4" aria-hidden />
              {labels.openPreview}
            </a>
          </div>
          <iframe
            key={`${n}-${doc}`}
            src={`${fileUrl("preview", doc)}#navpanes=0&view=FitH`} // PDF open options: no thumbnail sidebar, fit the page width
            title={`${labels.doc[doc]} · ${fill(labels.version, { n })}`}
            className="h-[70vh] min-h-[420px] w-full rounded-[2px] border bg-muted shadow-lift"
          />
        </div>
      ) : (
        <p className="ruled rounded-md border border-dashed p-4 text-sm text-muted-foreground">{labels.boqNote}</p>
      )}

      <section aria-labelledby="inserted" className="space-y-2">
        <h3 id="inserted" className="font-display text-lg font-extrabold tracking-tight">
          {labels.insertedTitle} · {labels.doc[doc]}
        </h3>
        <p className="text-sm text-muted-foreground">{labels.insertedHint}</p>
        <div className="max-h-96 overflow-auto rounded-md border bg-card">
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-muted text-left text-[11px] tracking-[0.08em] uppercase font-bold">
              <tr>
                <th className="px-3 py-2 font-semibold whitespace-nowrap">{doc === "boq" ? labels.cell : labels.page}</th>
                <th className="px-3 py-2 font-semibold">{labels.field}</th>
                <th className="px-3 py-2 font-semibold">{labels.inserted}</th>
              </tr>
            </thead>
            <tbody>
              {inserted.map((item, i) => (
                <tr key={i} className="border-t border-rule align-top">
                  <td className="figures px-3 py-2 font-mono whitespace-nowrap">
                    {item.cell ? fill(labels.row, { r: item.cell[0] + 1, c: item.cell[1] + 1 }) : item.page}
                  </td>
                  <td className="px-3 py-2 text-muted-foreground">{item.label}</td>
                  <td className="px-3 py-2 break-words">{item.text}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section aria-labelledby="checks" className="space-y-2">
        <h3 id="checks" className="font-display text-lg font-extrabold tracking-tight">
          {labels.checksTitle}
        </h3>
        <ul className="space-y-1.5">
          {checks.map((c) => (
            <li key={`${c.document}-${c.check}`} className="flex items-start gap-2 text-[15px]">
              {c.ok ? (
                <CheckCircle2 className="mt-0.5 size-5 shrink-0 text-success" aria-label="OK" />
              ) : (
                <XCircle className="mt-0.5 size-5 shrink-0 text-danger" aria-label="Failed" />
              )}
              <span>
                {labels.checkNames[c.check] ?? c.check}
                <span className="text-muted-foreground"> · {labels.checkDoc[c.document] ?? c.document}</span>
                {c.detail && <span className="block text-sm text-danger">{c.detail}</span>}
              </span>
            </li>
          ))}
        </ul>
      </section>

      {version.approved_at ? (
        <section aria-labelledby="final" className="relative space-y-3 overflow-hidden rounded-md border bg-card p-5 shadow-paper">
          {/* the seal */}
          <span
            aria-hidden
            className="pointer-events-none absolute -top-3 -right-3 grid size-28 rotate-[-14deg] animate-[stamp_260ms_cubic-bezier(.2,.9,.3,1.3)_both] place-items-center rounded-full border-[3px] border-double border-brand-accent text-center text-[11px] tracking-[0.16em] text-brand-accent uppercase font-bold"
          >
            {labels.approvedTitle}
          </span>
          <h3 id="final" className="flex flex-wrap items-center gap-2 font-semibold">
            <Pill tone="success" label={labels.approvedTitle} />
            <span className="text-sm font-normal text-muted-foreground">
              {fill(labels.approvedOn, { date: formatDateTime(version.approved_at, locale) })}
            </span>
          </h3>
          <p className="text-[15px] font-medium">{labels.downloads}</p>
          <div className="flex flex-wrap gap-2">
            {(["dtp", "notice", "boq"] as DocKey[]).filter((d) => version.downloads.includes(d)).map((d) => (
              <a
                key={d}
                href={fileUrl("download", d)}
                className="inline-flex h-10 items-center gap-2 rounded-xl border border-primary/30 bg-card px-4 text-[15px] font-medium transition-colors duration-150 hover:bg-primary hover:text-primary-foreground"
              >
                <Download className="size-4" aria-hidden />
                {labels.download[d]}
              </a>
            ))}
          </div>
        </section>
      ) : version.current ? (
        <section aria-labelledby="approve" className="space-y-3 rounded-md border border-brand-accent/40 bg-card p-5 shadow-paper">
          <h3 id="approve" className="font-display text-lg font-extrabold tracking-tight">
            {labels.approveTitle}
          </h3>
          <p className="text-sm text-muted-foreground">{labels.approveHint}</p>
          <ApproveForm
            locale={locale}
            draftId={draftId}
            version={n}
            labels={{ approveCheck: labels.approveCheck, approve: fill(labels.approve, { n }) }}
            errors={errors}
          />
        </section>
      ) : (
        <p className="rounded-md border border-warning/40 bg-warning-soft p-3 text-sm text-warning">{labels.notCurrent}</p>
      )}
    </div>
  );
}
