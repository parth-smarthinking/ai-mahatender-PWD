"use client";

import { AlertCircle, FileText, Loader2, Sheet, Upload } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState, type ChangeEvent, type FormEvent } from "react";

import type { Locale } from "@/i18n/config";
import { REGIONS, type Region } from "@/lib/regions";

import { Button } from "./ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "./ui/card";
import { Input } from "./ui/input";
import { Label } from "./ui/label";
import { Textarea } from "./ui/textarea";

type Paper = "dtp" | "notice" | "boq";
const PAPERS: { key: Paper; accept: string }[] = [
  { key: "dtp", accept: ".pdf,application/pdf" },
  { key: "notice", accept: ".pdf,application/pdf" },
  { key: "boq", accept: ".pdf,.xls,.xlsx,application/pdf,application/vnd.ms-excel,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" },
];

type Detail = "reference_no" | "title" | "estimated_cost" | "emd_amount" | "bid_end" | "completion_months";
const NO_DETAILS: Record<Detail, string> = {
  reference_no: "",
  title: "",
  estimated_cost: "",
  emd_amount: "",
  bid_end: "",
  completion_months: "",
};

export interface UploadTenderLabels {
  filesTitle: string;
  filesHint: string;
  papers: Record<Paper, string>;
  chooseFile: string;
  upload: string;
  uploading: string;
  uploadNote: string;
  noCost: string;
  detailsTitle: string;
  detailsHint: string;
  fromFiles: string;
  fields: Record<Detail, string>;
  duplicate: string;
  openTender: string;
  needFile: string;
  failed: string;
  region: string;
  regionAuto: string;
}

type Problem =
  | { kind: "error"; text: string }
  | { kind: "noCost"; text: string }
  | { kind: "duplicate"; text: string; tenderId: string | null };

/**
 * Upload tender: the officer only adds the tender's papers (DTP, notice, BOQ: any of them) and
 * clicks Upload. The backend reads the details from the papers and creates the tender, then
 * this opens it. The officer may also type any detail; a typed value is used instead of what
 * the papers say. Only if neither gives the estimated cost is the officer asked for it.
 */
export function UploadTenderForm({
  locale,
  departmentId,
  labels,
  regionNames,
}: {
  locale: Locale;
  departmentId: string | null; // admins: the tender goes to their own department
  labels: UploadTenderLabels;
  regionNames: Record<Region, string>;
}) {
  const router = useRouter();
  const [files, setFiles] = useState<Partial<Record<Paper, File>>>({});
  const [details, setDetails] = useState<Record<Detail, string>>(NO_DETAILS);
  const [region, setRegion] = useState(""); // empty: found from the district named in the papers
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const inputs = useRef<Partial<Record<Paper, HTMLInputElement | null>>>({});
  const chosen = Object.values(files).some(Boolean);

  async function upload(event: FormEvent) {
    event.preventDefault();
    if (!chosen) return setProblem({ kind: "error", text: labels.needFile });
    setBusy(true);
    setProblem(null);
    const form = new FormData();
    for (const { key } of PAPERS) if (files[key]) form.append(key, files[key]!, files[key]!.name);
    // The officer's own details: any typed value is used instead of what the files say
    for (const key of Object.keys(NO_DETAILS) as Detail[]) {
      const value = details[key].trim();
      if (!value) continue;
      if (key === "bid_end") form.append("bid_submission_end", `${value}:00+05:30`); // India time
      else form.append(key, value);
    }
    if (departmentId) form.append("department_id", departmentId);
    if (region) form.append("region", region);
    try {
      const res = await fetch("/api/tenders/upload", { method: "POST", body: form });
      let body: { id?: string; detail?: unknown } = {};
      try {
        body = await res.json();
      } catch {
        // no JSON: reported as failed below
      }
      if (res.ok && typeof body.id === "string") {
        router.push(`/${locale}/officer/tenders/${body.id}`);
        return;
      }
      const detail = body.detail as { code?: string; tender_id?: string | null; reference_no?: string } | string | undefined;
      if (typeof detail === "object" && detail?.code === "no_cost") {
        setProblem({ kind: "noCost", text: labels.noCost });
      } else if (typeof detail === "object" && detail?.code === "duplicate") {
        setProblem({
          kind: "duplicate",
          text: labels.duplicate.replace("{ref}", detail.reference_no ?? ""),
          tenderId: detail.tender_id ?? null,
        });
      } else {
        setProblem({ kind: "error", text: typeof detail === "string" ? detail : labels.failed });
      }
    } catch {
      setProblem({ kind: "error", text: labels.failed });
    }
    setBusy(false);
  }

  const set = (key: Detail) => (e: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
    setDetails((now) => ({ ...now, [key]: e.target.value }));

  return (
    <form onSubmit={upload} className="max-w-3xl">
      <Card>
        <CardHeader>
          <CardTitle>{labels.filesTitle}</CardTitle>
          <p className="text-[15px] text-muted-foreground">{labels.filesHint}</p>
        </CardHeader>
        <CardContent className="space-y-5">
          <ul className="divide-y rounded-xl border">
            {PAPERS.map(({ key, accept }) => (
              <li key={key} className="flex flex-wrap items-center gap-3 p-3">
                {key === "boq" ? (
                  <Sheet className="size-5 text-muted-foreground" aria-hidden />
                ) : (
                  <FileText className="size-5 text-muted-foreground" aria-hidden />
                )}
                <span className="w-32 font-semibold">{labels.papers[key]}</span>
                <span className="min-w-0 flex-1 truncate text-sm text-muted-foreground">{files[key]?.name ?? "—"}</span>
                <input suppressHydrationWarning
                  ref={(el) => {
                    inputs.current[key] = el;
                  }}
                  type="file"
                  accept={accept}
                  className="sr-only"
                  aria-label={labels.papers[key]}
                  onChange={(e) => setFiles((now) => ({ ...now, [key]: e.target.files?.[0] }))}
                />
                <Button type="button" variant="outline" onClick={() => inputs.current[key]?.click()}>
                  <Upload className="size-4" aria-hidden />
                  {labels.chooseFile}
                </Button>
              </li>
            ))}
          </ul>

          {problem && (
            <div
              role="alert"
              className={
                problem.kind === "noCost"
                  ? "space-y-3 rounded-xl bg-warning-soft p-3 text-[15px] text-warning"
                  : "space-y-2 rounded-xl bg-danger-soft p-3 text-[15px] text-danger"
              }
            >
              <p className="flex items-start gap-2">
                <AlertCircle className="mt-0.5 size-5 shrink-0" aria-hidden />
                {problem.text}
              </p>
              {problem.kind === "duplicate" && problem.tenderId && (
                <Link className="font-semibold underline" href={`/${locale}/officer/tenders/${problem.tenderId}`}>
                  {labels.openTender}
                </Link>
              )}
            </div>
          )}
          <section aria-labelledby="up-details" className="space-y-4 rounded-xl border p-4">
            <div>
              <h3 id="up-details" className="font-semibold">{labels.detailsTitle}</h3>
              <p className="text-sm text-muted-foreground">{labels.detailsHint}</p>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="up-reference">{labels.fields.reference_no}</Label>
              <Input id="up-reference" maxLength={100} className="h-11" placeholder={labels.fromFiles}
                value={details.reference_no} onChange={set("reference_no")} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="up-title">{labels.fields.title}</Label>
              <Textarea id="up-title" maxLength={500} rows={2} placeholder={labels.fromFiles}
                value={details.title} onChange={set("title")} />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="up-cost">{labels.fields.estimated_cost}</Label>
                <Input id="up-cost" type="number" min={1} step="0.01" inputMode="decimal" className="h-11"
                  placeholder={labels.fromFiles} aria-invalid={problem?.kind === "noCost" || undefined}
                  value={details.estimated_cost} onChange={set("estimated_cost")} />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="up-emd">{labels.fields.emd_amount}</Label>
                <Input id="up-emd" type="number" min={0} step="0.01" inputMode="decimal" className="h-11"
                  placeholder={labels.fromFiles} value={details.emd_amount} onChange={set("emd_amount")} />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="up-bid-end">{labels.fields.bid_end}</Label>
                <Input id="up-bid-end" type="datetime-local" className="h-11"
                  value={details.bid_end} onChange={set("bid_end")} />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="up-months">{labels.fields.completion_months}</Label>
                <Input id="up-months" type="number" min={1} max={120} className="h-11" placeholder={labels.fromFiles}
                  value={details.completion_months} onChange={set("completion_months")} />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="up-region">{labels.region}</Label>
                <select suppressHydrationWarning id="up-region" value={region} onChange={(e) => setRegion(e.target.value)}
                  className="h-11 w-full rounded-md border bg-card px-3 text-[15px] shadow-xs">
                  <option value="">{labels.regionAuto}</option>
                  {REGIONS.map((r) => (
                    <option key={r} value={r}>{regionNames[r]}</option>
                  ))}
                </select>
              </div>
            </div>
          </section>

          <div className="space-y-1">
            <Button type="submit" size="lg" disabled={!chosen || busy}>
              {busy ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <Upload className="size-5" aria-hidden />}
              {busy ? labels.uploading : labels.upload}
            </Button>
            <p className="text-sm text-muted-foreground">{labels.uploadNote}</p>
          </div>
        </CardContent>
      </Card>
    </form>
  );
}
