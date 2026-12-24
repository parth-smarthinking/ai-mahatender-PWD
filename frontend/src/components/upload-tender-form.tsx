"use client";

import { AlertCircle, AlertTriangle, Check, FilePlus2, FileText, Loader2, PencilLine, RotateCcw, ScanText, Sheet, Upload, X } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState, type DragEvent, type FormEvent, type ReactNode } from "react";

import type { Locale } from "@/i18n/config";
import { fill, formatShortINR } from "@/lib/format";
import { isRegion, REGIONS, type Region } from "@/lib/regions";

import { Button } from "./ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "./ui/card";
import { Input } from "./ui/input";
import { Label } from "./ui/label";
import { Textarea } from "./ui/textarea";

type Kind = "notice" | "dtp" | "boq";
const KINDS: Kind[] = ["notice", "dtp", "boq"];
const ACCEPT =
  ".pdf,.xls,.xlsx,application/pdf,application/vnd.ms-excel,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
const isExcel = (name: string) => /\.xlsx?$/i.test(name);

type Detail = "reference_no" | "title" | "estimated_cost" | "emd_amount" | "bid_end" | "completion_months";
const DETAILS: Detail[] = ["reference_no", "title", "estimated_cost", "emd_amount", "bid_end", "completion_months"];
// The backend's name of a detail, where it differs from the form's
const READ_AS: Partial<Record<Detail, string>> = { emd_amount: "emd" };

/** A detail found in the papers, and where it is printed. */
interface Found {
  value: string;
  quote: string;
  file: string | null; // null: found, but not on which page
  page: number | null;
}

/** Answer of POST /api/tenders/read-papers. */
interface Reading {
  files: { name: string; position: number; kinds: Kind[]; kinds_found: boolean; pages: number | null; scanned_pages: number; readable: boolean }[];
  values: Record<string, Found>;
  region: string | null;
  several_works: boolean;
  duplicate: Duplicate | null;
  same_files: Duplicate | null; // a tender made from one of these files, under another reference
}

interface Duplicate {
  reference_no: string;
  tender_id: string | null;
}

interface Paper {
  id: number;
  file: File;
  kinds: Kind[];
  kindsChosen: boolean; // by the officer: a new reading does not change them
  info?: Reading["files"][number];
}

export interface UploadTenderLabels {
  filesTitle: string;
  filesHint: string;
  drop: string;
  dropHint: string;
  chooseFile: string;
  addMore: string;
  papers: Record<Kind, string>;
  contains: string;
  containsHint: string;
  chooseContents: string;
  kindsGuessed: string;
  pages: string;
  onePage: string;
  excel: string;
  remove: string;
  wrongType: string;
  allScanned: string;
  someScanned: string;
  unreadable: string;
  detailsTitle: string;
  detailsWaiting: string;
  reading: string;
  foundAll: string;
  foundSome: string;
  foundNone: string;
  severalWorks: string;
  fromPage: string;
  fromFile: string;
  fromFilePage: string;
  fromPapers: string;
  printed: string;
  edited: string;
  restore: string;
  typed: string;
  notFound: string;
  needed: string;
  optional: string;
  referenceEmpty: string;
  titleEmpty: string;
  regionFound: string;
  regionNone: string;
  upload: string;
  uploading: string;
  waitReading: string;
  waitContents: string;
  waitCost: string;
  waitFile: string;
  noCost: string;
  duplicate: string;
  openTender: string;
  samePapers: string;
  failed: string;
  readFailed: string;
  retry: string;
  region: string;
  fields: Record<Detail, string>;
}

/** The found value as its input shows it. */
function shown(detail: Detail, found: Found | undefined): string {
  if (!found) return "";
  // A date alone closes at 5 pm, the usual Mahatenders practice (the backend does the same)
  if (detail === "bid_end" && found.value.length === 10) return `${found.value}T17:00`;
  return found.value;
}

/**
 * Upload tender. The officer adds the tender's papers without sorting them: separate files, or
 * one PDF with the notice, DTP and BOQ. They are read at once: each file shows what it contains,
 * and the details found are filled in, each with the page it came from. The officer corrects
 * anything and creates the tender; what is on the screen is what is saved.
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
  const input = useRef<HTMLInputElement>(null);
  const nextId = useRef(0);
  const readingNo = useRef(0); // only the newest reading counts: files can change meanwhile
  const [papers, setPapers] = useState<Paper[]>([]);
  const [reading, setReading] = useState(false);
  const [result, setResult] = useState<Reading | null>(null);
  // What the officer typed. A detail not in here shows the value found in the papers.
  const [typed, setTyped] = useState<Partial<Record<Detail | "region", string>>>({});
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [readError, setReadError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [taken, setTaken] = useState<Duplicate | null>(null); // the reference exists already

  const foundOf = (d: Detail) => result?.values[READ_AS[d] ?? d];
  const valueOf = (d: Detail) => typed[d] ?? shown(d, foundOf(d));
  const region = typed.region ?? result?.region ?? "";
  const foundCount = DETAILS.filter((d) => foundOf(d)).length;
  const sameReference = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();
  const duplicate = taken && sameReference(taken.reference_no, valueOf("reference_no")) ? taken : null;

  async function read(list: Paper[]) {
    const mine = ++readingNo.current;
    setReadError(null);
    setError(null);
    if (!list.length) {
      setResult(null);
      setReading(false);
      return;
    }
    setReading(true);
    const form = new FormData();
    for (const { file } of list) form.append("files", file, file.name);
    let answer: Reading | null = null;
    let problem = labels.readFailed;
    try {
      const res = await fetch("/api/tenders/read-papers", { method: "POST", body: form });
      const body = await res.json();
      if (res.ok) answer = body;
      else if (res.status === 422 && typeof body.detail === "string") problem = body.detail;
    } catch {
      // reported below
    }
    if (mine !== readingNo.current) return;
    setReading(false);
    setResult(answer);
    if (!answer) return setReadError(problem);
    const { files, duplicate: known } = answer;
    setTaken(known);
    // Sent but not in the answer: the same file as another one, under a second name
    const infos = new Map(files.map((info) => [list[info.position]?.id, info]));
    setPapers((now) =>
      now.flatMap((p) => {
        const info = infos.get(p.id);
        return info ? [{ ...p, info, kinds: p.kindsChosen ? p.kinds : info.kinds }] : [];
      }),
    );
  }

  function add(files: FileList | null) {
    if (!files?.length || busy) return;
    const chosen = [...files];
    const wrong = chosen.find((f) => !/\.(pdf|xlsx?)$/i.test(f.name));
    const fresh = chosen
      .filter((f) => /\.(pdf|xlsx?)$/i.test(f.name))
      // The same file again replaces nothing; it is simply already there
      .filter((f) => !papers.some((p) => p.file.name === f.name && p.file.size === f.size))
      .map((file) => ({ id: nextId.current++, file, kinds: isExcel(file.name) ? (["boq"] as Kind[]) : [], kindsChosen: false }));
    if (fresh.length) {
      const list = [...papers, ...fresh];
      setPapers(list);
      void read(list);
    }
    if (wrong) setError(fill(labels.wrongType, { name: wrong.name }));
  }

  function remove(id: number) {
    const list = papers.filter((p) => p.id !== id);
    setPapers(list);
    void read(list);
  }

  function toggle(id: number, kind: Kind) {
    setPapers((now) =>
      now.map((p) =>
        p.id === id
          ? { ...p, kindsChosen: true, kinds: KINDS.filter((k) => (k === kind) !== p.kinds.includes(k)) }
          : p,
      ),
    );
  }

  function drop(event: DragEvent) {
    event.preventDefault();
    setDragging(false);
    add(event.dataTransfer.files);
  }

  const wait = !papers.length
    ? labels.waitFile
    : reading
      ? labels.waitReading
      : papers.some((p) => !p.kinds.length)
        ? labels.waitContents
        : !valueOf("estimated_cost").trim()
          ? labels.waitCost
          : null;

  async function create(event: FormEvent) {
    event.preventDefault();
    if (wait || busy) return;
    setBusy(true);
    setError(null);
    const form = new FormData();
    for (const p of papers) {
      form.append("files", p.file, p.file.name);
      form.append("kinds", p.kinds.join(","));
    }
    form.append("reviewed", "true"); // the officer saw every detail: an empty one stays empty
    for (const d of DETAILS) {
      const value = valueOf(d).trim();
      if (!value) continue;
      if (d === "bid_end") form.append("bid_submission_end", `${value.slice(0, 16)}:00+05:30`); // India time
      else form.append(d, value);
    }
    if (departmentId) form.append("department_id", departmentId);
    if (region) form.append("region", region);
    try {
      const res = await fetch("/api/tenders/upload", { method: "POST", body: form });
      const body = await res.json();
      if (res.ok && typeof body.id === "string") {
        router.push(`/${locale}/officer/tenders/${body.id}`);
        return;
      }
      const detail = body.detail as ({ code?: string } & Partial<Duplicate>) | string | undefined;
      if (typeof detail === "object" && detail?.code === "duplicate") {
        setTaken({ reference_no: detail.reference_no ?? "", tender_id: detail.tender_id ?? null });
      } else if (typeof detail === "object" && detail?.code === "no_cost") {
        setError(labels.noCost);
      } else {
        setError(typeof detail === "string" ? detail : labels.failed);
      }
    } catch {
      setError(labels.failed);
    }
    setBusy(false);
  }

  const summary = reading
    ? labels.reading
    : foundCount === DETAILS.length
      ? fill(labels.foundAll, { total: DETAILS.length })
      : foundCount
        ? fill(labels.foundSome, { n: foundCount, total: DETAILS.length })
        : labels.foundNone;

  const inputClass = reading ? "h-11 animate-pulse" : "h-11";

  /** Props shared by every detail's input. */
  const field = (d: Detail) => ({
    id: `up-${d}`,
    value: valueOf(d),
    "aria-describedby": `up-${d}-note`,
    disabled: reading || busy,
    onChange: (e: { target: { value: string } }) => setTyped((now) => ({ ...now, [d]: e.target.value })),
  });

  /** The line under an input: where the value came from, or that it was not found. */
  function note(d: Detail, whenEmpty: string) {
    const found = foundOf(d);
    const value = valueOf(d);
    const changed = found !== undefined && value !== shown(d, found);
    const amount = d === "estimated_cost" || d === "emd_amount" ? Number(value) : 0;
    let line: ReactNode;
    if (reading) line = null;
    else if (changed) {
      line = (
        <>
          <Tag tone="info" icon={<PencilLine />}>{labels.edited}</Tag>
          <button
            type="button"
            className="inline-flex items-center gap-1 font-semibold text-primary underline-offset-4 hover:underline"
            onClick={() => setTyped((now) => ({ ...now, [d]: undefined }))}
          >
            <RotateCcw className="size-3.5" aria-hidden />
            {labels.restore}
          </button>
        </>
      );
    } else if (found) {
      const place =
        found.file === null
          ? labels.fromPapers
          : found.page === null
            ? fill(labels.fromFile, { file: found.file })
          : papers.length > 1
            ? fill(labels.fromFilePage, { file: found.file, page: found.page })
            : fill(labels.fromPage, { page: found.page });
      line = (
        <>
          <Tag tone="success" icon={<ScanText />}>{place}</Tag>
          <span className="min-w-0 basis-full truncate" title={found.quote}>
            {labels.printed} “{found.quote}”
          </span>
        </>
      );
    } else if (value.trim()) line = <Tag tone="info" icon={<PencilLine />}>{labels.typed}</Tag>;
    else {
      line = (
        <>
          <Tag tone="warning" icon={<AlertTriangle />}>{labels.notFound}</Tag>
          <span>{whenEmpty}</span>
        </>
      );
    }
    return (
      <div id={`up-${d}-note`} className="flex min-h-6 flex-wrap items-center gap-x-2 gap-y-1 text-[13px] text-muted-foreground">
        {amount > 0 && !reading && <span className="font-semibold text-foreground">{formatShortINR(amount, locale)}</span>}
        {line}
      </div>
    );
  }

  return (
    <form onSubmit={create} className="max-w-3xl space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>{labels.filesTitle}</CardTitle>
          <p className="text-[15px] text-muted-foreground">{labels.filesHint}</p>
        </CardHeader>
        <CardContent className="space-y-4">
          {papers.length > 0 && (
            <ul className="divide-y rounded-xl border">
              {papers.map((p) => (
                <PaperRow key={p.id} paper={p} reading={reading} disabled={busy} labels={labels} onToggle={(k) => toggle(p.id, k)} onRemove={() => remove(p.id)} />
              ))}
            </ul>
          )}

          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={drop}
            className={`flex flex-wrap items-center justify-center gap-x-5 gap-y-3 rounded-xl border-2 border-dashed px-5 text-center transition-colors ${
              papers.length ? "py-4" : "flex-col py-9"
            } ${dragging ? "border-primary bg-accent" : "border-input bg-muted/40"}`}
          >
            {!papers.length && <FilePlus2 className="size-9 text-primary" aria-hidden />}
            {!papers.length && (
              <div>
                <p className="text-base font-semibold">{labels.drop}</p>
                <p className="text-sm text-muted-foreground">{labels.dropHint}</p>
              </div>
            )}
            <input suppressHydrationWarning
              ref={input}
              type="file"
              multiple
              accept={ACCEPT}
              className="sr-only"
              tabIndex={-1}
              aria-label={labels.chooseFile}
              onChange={(e) => {
                add(e.target.files);
                e.target.value = ""; // so the same file can be chosen again after removing it
              }}
            />
            <Button type="button" variant="outline" disabled={busy} onClick={() => input.current?.click()}>
              <Upload className="size-4" aria-hidden />
              {papers.length ? labels.addMore : labels.chooseFile}
            </Button>
          </div>

          {readError && (
            <Notice tone="danger">
              {readError}{" "}
              <button type="button" className="font-semibold underline" onClick={() => void read(papers)}>
                {labels.retry}
              </button>
            </Notice>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>{labels.detailsTitle}</CardTitle>
          <p role="status" className="flex items-center gap-2 text-[15px] text-muted-foreground">
            {reading && <Loader2 className="size-4 shrink-0 animate-spin" aria-hidden />}
            {papers.length ? (readError ? labels.foundNone : summary) : labels.detailsWaiting}
          </p>
        </CardHeader>
        {papers.length > 0 && (
          <CardContent className="space-y-5">
            {result?.several_works && !reading && <Notice tone="warning">{labels.severalWorks}</Notice>}
            {result?.same_files && !reading && (
              <Notice tone="warning">
                {fill(labels.samePapers, { ref: result.same_files.reference_no })}{" "}
                {result.same_files.tender_id && (
                  <Link className="font-semibold underline" href={`/${locale}/officer/tenders/${result.same_files.tender_id}`}>
                    {labels.openTender}
                  </Link>
                )}
              </Notice>
            )}
            <div className="space-y-1.5">
              <Label htmlFor="up-reference_no">{labels.fields.reference_no}</Label>
              <Input {...field("reference_no")} maxLength={100} className={inputClass} />
              {note("reference_no", labels.referenceEmpty)}
              {duplicate && !reading && (
                <Notice tone="danger">
                  {fill(labels.duplicate, { ref: duplicate.reference_no })}{" "}
                  {duplicate.tender_id && (
                    <Link className="font-semibold underline" href={`/${locale}/officer/tenders/${duplicate.tender_id}`}>
                      {labels.openTender}
                    </Link>
                  )}
                </Notice>
              )}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="up-title">{labels.fields.title}</Label>
              <Textarea {...field("title")} maxLength={500} rows={3} className={reading ? "animate-pulse" : undefined} />
              {note("title", labels.titleEmpty)}
            </div>
            <div className="grid gap-x-4 gap-y-5 sm:grid-cols-2">
              <div className="min-w-0 space-y-1.5">
                <Label htmlFor="up-estimated_cost">{labels.fields.estimated_cost}</Label>
                <Input {...field("estimated_cost")} type="number" min={1} step="0.01" inputMode="decimal" required className={inputClass} />
                {note("estimated_cost", labels.needed)}
              </div>
              <div className="min-w-0 space-y-1.5">
                <Label htmlFor="up-emd_amount">{labels.fields.emd_amount}</Label>
                <Input {...field("emd_amount")} type="number" min={0} step="0.01" inputMode="decimal" className={inputClass} />
                {note("emd_amount", labels.optional)}
              </div>
              <div className="min-w-0 space-y-1.5">
                <Label htmlFor="up-bid_end">{labels.fields.bid_end}</Label>
                <Input {...field("bid_end")} type="datetime-local" className={inputClass} />
                {note("bid_end", labels.optional)}
              </div>
              <div className="min-w-0 space-y-1.5">
                <Label htmlFor="up-completion_months">{labels.fields.completion_months}</Label>
                <Input {...field("completion_months")} type="number" min={1} max={120} className={inputClass} />
                {note("completion_months", labels.optional)}
              </div>
              <div className="min-w-0 space-y-1.5">
                <Label htmlFor="up-region">{labels.region}</Label>
                <select suppressHydrationWarning id="up-region" value={region} disabled={reading || busy}
                  onChange={(e) => setTyped((now) => ({ ...now, region: e.target.value }))}
                  className="h-11 w-full rounded-md border bg-card px-3 text-[15px] shadow-xs disabled:opacity-50">
                  <option value="">{labels.regionNone}</option>
                  {REGIONS.map((r) => (
                    <option key={r} value={r}>{regionNames[r]}</option>
                  ))}
                </select>
                {!reading && isRegion(result?.region) && region === result?.region && (
                  <div className="flex min-h-6 items-center"><Tag tone="success" icon={<ScanText />}>{labels.regionFound}</Tag></div>
                )}
              </div>
            </div>
          </CardContent>
        )}
      </Card>

      {error && <Notice tone="danger">{error}</Notice>}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <Button type="submit" size="lg" disabled={!!wait || busy || !!duplicate}>
          {busy ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <Check className="size-5" aria-hidden />}
          {busy ? labels.uploading : labels.upload}
        </Button>
        {wait && <p className="text-sm text-muted-foreground">{wait}</p>}
      </div>
    </form>
  );
}

/** One added file: its name and pages, and what it contains (several at once is normal). */
function PaperRow({
  paper,
  reading,
  disabled,
  labels,
  onToggle,
  onRemove,
}: {
  paper: Paper;
  reading: boolean;
  disabled: boolean;
  labels: UploadTenderLabels;
  onToggle: (kind: Kind) => void;
  onRemove: () => void;
}) {
  const { file, info, kinds } = paper;
  const excel = isExcel(file.name);
  const pending = reading && !info;
  const size = excel ? labels.excel : info?.pages === 1 ? labels.onePage : info?.pages ? fill(labels.pages, { n: info.pages }) : null;
  const problem = !info
    ? null
    : !info.readable
      ? labels.unreadable
      : info.pages && info.scanned_pages === info.pages
        ? labels.allScanned
        : null;
  // Blank pages and drawings are normal in a DTP: said quietly, not as a warning
  const partly = info && !problem && info.scanned_pages > 0
    ? fill(labels.someScanned, { n: info.scanned_pages, total: info.pages ?? 0 })
    : null;
  const Icon = excel ? Sheet : FileText;

  return (
    <li className="space-y-2.5 p-4">
      <div className="flex items-center gap-3">
        <Icon className="size-5 shrink-0 text-muted-foreground" aria-hidden />
        <span className="min-w-0 truncate font-semibold" title={file.name}>{file.name}</span>
        {size && <span className="shrink-0 text-sm text-muted-foreground">{size}</span>}
        <Button type="button" variant="ghost" size="icon" className="ml-auto shrink-0" disabled={disabled} onClick={onRemove} aria-label={fill(labels.remove, { name: file.name })}>
          <X className="size-4" aria-hidden />
        </Button>
      </div>
      {pending ? (
        <p className="flex items-center gap-2 pl-8 text-sm text-muted-foreground">
          <Loader2 className="size-4 animate-spin" aria-hidden />
          {labels.reading}
        </p>
      ) : (
        <div role="group" aria-label={`${labels.contains}: ${file.name}`} className="flex flex-wrap items-center gap-2 pl-8">
          <span className="text-sm text-muted-foreground">{labels.contains}</span>
          {KINDS.filter((k) => !excel || k === "boq").map((k) => {
            const on = kinds.includes(k);
            return (
              <button
                key={k}
                type="button"
                aria-pressed={on}
                disabled={disabled || excel}
                onClick={() => onToggle(k)}
                className={`inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-sm font-semibold transition-colors ${
                  on ? "border-primary bg-primary text-primary-foreground" : "border-input bg-card text-muted-foreground hover:bg-accent hover:text-accent-foreground"
                }`}
              >
                {on && <Check className="size-3.5" aria-hidden />}
                {labels.papers[k]}
              </button>
            );
          })}
          {!kinds.length ? (
            <span className="text-sm font-semibold text-warning">{labels.chooseContents}</span>
          ) : (
            !excel && !paper.kindsChosen && <span className="text-[13px] text-muted-foreground">{info && !info.kinds_found ? labels.kindsGuessed : labels.containsHint}</span>
          )}
        </div>
      )}
      {partly && <p className="pl-8 text-[13px] text-muted-foreground">{partly}</p>}
      {problem && (
        <p className="flex items-start gap-2 pl-8 text-sm text-warning">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
          {problem}
        </p>
      )}
    </li>
  );
}

const TONES = {
  success: "bg-success-soft text-success",
  warning: "bg-warning-soft text-warning",
  info: "bg-info-soft text-info",
  danger: "bg-danger-soft text-danger",
};

function Tag({ tone, icon, children }: { tone: keyof typeof TONES; icon: ReactNode; children: ReactNode }) {
  return (
    <span className={`inline-flex max-w-full items-center gap-1 rounded-full px-2 py-0.5 text-[13px] font-semibold [&>svg]:size-3.5 [&>svg]:shrink-0 ${TONES[tone]}`}>
      {icon}
      <span className="truncate">{children}</span>
    </span>
  );
}

function Notice({ tone, children }: { tone: "warning" | "danger"; children: ReactNode }) {
  return (
    <div role="alert" className={`flex items-start gap-2 rounded-xl p-3 text-[15px] ${TONES[tone]}`}>
      <AlertCircle className="mt-0.5 size-5 shrink-0" aria-hidden />
      <p className="min-w-0">{children}</p>
    </div>
  );
}
