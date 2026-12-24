import {
  AlertTriangle,
  Bot,
  ChevronDown,
  CircleAlert,
  Download,
  FileSpreadsheet,
  FileText,
  Image as ImageIcon,
  Loader2,
  Lock,
  ScanLine,
} from "lucide-react";
import type { ReactNode } from "react";

import type { AiState, ApiDocument } from "@/lib/tenders-api";

import { Pill } from "./status-badge";

const sizeText = (bytes: number) =>
  bytes >= 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;

function TypeIcon({ contentType }: { contentType: string }) {
  if (contentType.includes("spreadsheet")) return <FileSpreadsheet className="size-5" aria-hidden />;
  if (contentType.startsWith("image/")) return <ImageIcon className="size-5" aria-hidden />;
  return <FileText className="size-5" aria-hidden />;
}

export interface AiSummary {
  state: AiState;
  typeLabel?: string; // what the AI says the file is
  confidence?: number;
  toReview?: number; // low-confidence fields
  issues?: number;
  mismatchLabel?: string; // set when the AI disagrees with the type it was uploaded as
}

/**
 * One uploaded file: what the inspect job found (pages, scanned, damaged...) and, below it,
 * what the AI read (step 5). The AI part folds open; `children` is the full reading.
 */
export function DocumentRow({
  doc,
  typeLabel,
  ai,
  labels,
  children,
}: {
  doc: ApiDocument;
  typeLabel: string;
  ai: AiSummary;
  labels: {
    status: Record<ApiDocument["status"], string>;
    scanned: string;
    pages: string;
    password: string;
    corrupt: string;
    download: string;
    ai: {
      queued: string;
      reading: string;
      failed: string;
      aiSays: string;
      sure: string;
      toReview: string;
      issues: string;
    };
  };
  children?: ReactNode;
}) {
  const q = doc.quality;
  const fill = (s: string, v: Record<string, string | number>) => s.replace(/\{(\w+)\}/g, (_, k: string) => String(v[k] ?? ""));

  return (
    <li className="py-3">
      <div className="flex flex-wrap items-center gap-3">
        <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-secondary text-primary">
          <TypeIcon contentType={doc.content_type} />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-[15px] font-medium">{typeLabel}</p>
          <p className="truncate font-mono text-xs text-muted-foreground">
            {doc.original_filename} · {sizeText(doc.size_bytes)}
            {q.pages ? ` · ${labels.pages.replace("{n}", String(q.pages))}` : ""}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {doc.status === "failed" && ai.state !== "failed" ? (
            <Pill
              tone="danger"
              Icon={q.problem === "password_protected" ? Lock : CircleAlert}
              label={q.problem === "password_protected" ? labels.password : q.problem === "corrupt" ? labels.corrupt : labels.status.failed}
            />
          ) : q.needs_ocr ? (
            <Pill tone="neutral" Icon={ScanLine} label={labels.scanned} />
          ) : null}
          <a
            href={`/api/documents/${doc.id}/download`}
            className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-sm font-medium text-primary hover:bg-secondary"
          >
            <Download className="size-4" aria-hidden />
            {labels.download}
          </a>
        </div>
      </div>

      {/* AI line (step 5) */}
      <div className="mt-2 pl-12">
        {ai.state === "checking" && <Pill tone="info" Icon={Loader2} label={labels.status.processing} className="[&_svg]:animate-spin" />}
        {ai.state === "queued" && <Pill tone="info" label={labels.ai.queued} />}
        {ai.state === "reading" && <Pill tone="info" Icon={Loader2} label={labels.ai.reading} className="[&_svg]:animate-spin" />}
        {ai.state === "failed" && <Pill tone="danger" Icon={CircleAlert} label={labels.ai.failed} />}
        {ai.state === "notRead" && doc.status === "processed" && (
          <Pill tone="neutral" label={labels.status.processed} />
        )}
        {ai.state === "done" && (
          <details className="group/ai">
            <summary className="flex cursor-pointer list-none flex-wrap items-center gap-2 [&::-webkit-details-marker]:hidden">
              <Pill
                tone={!ai.mismatchLabel && !ai.toReview && (ai.confidence ?? 0) >= 0.8 ? "success" : "warning"}
                Icon={Bot}
                label={`${fill(labels.ai.aiSays, { type: ai.typeLabel ?? "" })} · ${fill(labels.ai.sure, { pct: Math.round((ai.confidence ?? 0) * 100) })}`}
              />
              {ai.mismatchLabel && <Pill tone="warning" Icon={AlertTriangle} label={ai.mismatchLabel} />}
              {!!ai.toReview && <Pill tone="warning" Icon={AlertTriangle} label={fill(labels.ai.toReview, { n: ai.toReview })} />}
              {!!ai.issues && <Pill tone="neutral" label={`${ai.issues} ${labels.ai.issues.toLowerCase()}`} />}
              <ChevronDown className="size-4 text-muted-foreground transition-transform group-open/ai:rotate-180" aria-hidden />
            </summary>
            <div className="mt-3">{children}</div>
          </details>
        )}
      </div>
    </li>
  );
}
