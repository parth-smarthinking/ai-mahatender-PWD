"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState, type DragEvent, type FormEvent, type ReactNode } from "react";

import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries";
import { fill } from "@/lib/format";
import { isRegion, REGIONS, type Region } from "@/lib/regions";
import { cn } from "@/lib/utils";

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

type UploadTenderLabels = Dictionary["uploadTender"];

/** The found value as its input shows it. */
function shown(detail: Detail, found: Found | undefined): string {
  if (!found) return "";
  // A date alone closes at 5 pm, the usual Mahatenders practice (the backend does the same)
  if (detail === "bid_end" && found.value.length === 10) return `${found.value}T17:00`;
  return found.value;
}

/** 6215800 -> "62,15,800", also while it is not a whole number yet. */
function grouped(value: string): string {
  const [whole, rest] = value.split(".");
  if (!/^\d+$/.test(whole)) return value;
  return `${new Intl.NumberFormat("en-IN").format(BigInt(whole))}${rest === undefined ? "" : `.${rest}`}`;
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
  office,
  labels,
  regionNames,
}: {
  locale: Locale;
  departmentId: string | null; // admins: the tender goes to their own department
  office: string; // the division that the tender is saved for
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
  const [adding, setAdding] = useState(true); // step 1; the details open when the papers are read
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
      setAdding(true);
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
    setAdding(false);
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

  const pages = papers.reduce((sum, p) => sum + (p.info?.pages ?? 0), 0);
  const step = busy ? 3 : adding || !papers.length ? 1 : 2;
  const steps = [labels.steps.papers, labels.steps.details, labels.steps.save];

  /** "Notice p. 1": the paper by what it is if it is one thing, else by its file name. */
  function placeOf(found: Found): string {
    if (!found.file) return labels.fromPapers;
    const kinds = papers.find((p) => p.file.name === found.file)?.kinds ?? [];
    const name = kinds.length === 1 ? labels.papers[kinds[0]] : found.file;
    return found.page === null ? name : fill(labels.page, { name, n: found.page });
  }

  /** The line under a field: where the value came from, that it was changed, or that it was not found. */
  function note(d: Detail, whenEmpty: string) {
    const found = foundOf(d);
    const value = valueOf(d);
    if (reading) return null;
    if (found && value !== shown(d, found)) {
      return (
        <span id={`up-${d}-note`} className="text-[0.6875rem] font-medium text-muted-foreground">
          {labels.edited}{" "}
          <button type="button" className="rg-link cursor-pointer" onClick={() => setTyped((now) => ({ ...now, [d]: undefined }))}>
            {labels.restore}
          </button>
        </span>
      );
    }
    if (found) {
      return (
        <span id={`up-${d}-note`} title={found.quote} className="text-[0.6875rem] font-medium text-accent-foreground">
          {placeOf(found)}
        </span>
      );
    }
    return value.trim() ? null : (
      <span id={`up-${d}-note`} className="text-[0.6875rem] font-medium text-warning">
        {whenEmpty}
      </span>
    );
  }

  /** What every field shares. A value from the papers has a dashed border until it is changed. */
  const field = (d: Detail) => ({
    value: valueOf(d),
    "data-ai": foundOf(d) !== undefined && valueOf(d) === shown(d, foundOf(d)),
    "aria-describedby": `up-${d}-note`,
    disabled: reading || busy,
    onChange: (e: { target: { value: string } }) => setTyped((now) => ({ ...now, [d]: e.target.value })),
  });
  /** Amounts are typed as digits and shown in Indian grouping. */
  const amount = (d: Detail) => ({
    ...field(d),
    value: grouped(valueOf(d)),
    inputMode: "decimal" as const,
    onChange: (e: { target: { value: string } }) => {
      const digits = e.target.value.replace(/[,\s₹]/g, "");
      if (/^\d*\.?\d{0,2}$/.test(digits)) setTyped((now) => ({ ...now, [d]: digits }));
    },
  });

  const box = "rg-input bg-card";
  const dropZone = (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={drop}
      className={cn("flex flex-col items-center gap-2.5 rounded-[0.25rem] border border-dashed px-4 py-8 text-center", dragging ? "border-primary bg-accent" : "border-[#bdbab3]")}
    >
      <p className="text-[0.875rem] font-bold">{labels.drop}</p>
      <p className="text-[0.75rem] text-muted-foreground">{labels.dropHint}</p>
      <button type="button" disabled={busy} onClick={() => input.current?.click()} className="rg-btn">
        {papers.length ? labels.addMore : labels.chooseFile}
      </button>
    </div>
  );

  return (
    <form onSubmit={create} className="flex flex-col gap-4">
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
      <ol className="grid grid-cols-3 overflow-hidden rounded-[0.375rem] border bg-card text-[0.8125rem]">
        {steps.map((name, i) => {
          const n = i + 1;
          return (
            <li
              key={name}
              aria-current={n === step ? "step" : undefined}
              className={cn(
                "border-r border-[#e4e2dd] px-3.5 py-2.5 last:border-r-0",
                n === step && "bg-[#e2e6e1] font-bold shadow-[inset_0_-3px_0_#2c6e68]",
                n > step && "text-muted-foreground",
              )}
            >
              {n < step ? <b className="text-[#155c33]">✓ {n}</b> : n} {name}
            </li>
          );
        })}
      </ol>

      <div className="flex flex-wrap items-start gap-5">
        <div className="flex min-w-0 flex-[2_1_37.625rem] flex-col gap-4 rounded-[0.375rem] border bg-card p-5">
          {readError && (
            <Notice tone="red">
              {readError}{" "}
              <button type="button" className="rg-link cursor-pointer" onClick={() => void read(papers)}>
                {labels.retry}
              </button>
            </Notice>
          )}
          {error && <Notice tone="red">{error}</Notice>}
          {step === 1 ? (
            <>
              <p className="text-[0.8125rem] text-[#3a3935]">{labels.filesHint}</p>
              {dropZone}
              {papers.length > 0 && !reading && (
                <button type="button" onClick={() => setAdding(false)} className="rg-btn h-10 self-end px-[1.125rem]">
                  {labels.next}
                </button>
              )}
              {reading && <p role="status" className="rg-box rg-teal">{labels.reading}</p>}
            </>
          ) : (
            <>
              <p role="status" className="rg-box rg-teal [line-height:normal]">
                {reading ? labels.reading : readError || !foundCount ? labels.foundNone : (
                  <>
                    {labels.readFiles.split("{what}")[0]}
                    <b>{papers.length === 1 ? fill(labels.filePages, { pages }) : fill(labels.filesPages, { n: papers.length, pages })}</b>
                    {labels.readFiles.split("{what}")[1]} {labels.readRest}
                  </>
                )}
              </p>
              {result?.several_works && !reading && <Notice tone="amber">{labels.severalWorks}</Notice>}
              {result?.same_files && !reading && (
                <Notice tone="amber">
                  {fill(labels.samePapers, { ref: result.same_files.reference_no })}{" "}
                  {result.same_files.tender_id && (
                    <Link className="rg-link" href={`/${locale}/officer/tenders/${result.same_files.tender_id}`}>
                      {labels.openTender}
                    </Link>
                  )}
                </Notice>
              )}
              {duplicate && !reading && (
                <Notice tone="red">
                  {fill(labels.duplicate, { ref: duplicate.reference_no })}{" "}
                  {duplicate.tender_id && (
                    <Link className="rg-link" href={`/${locale}/officer/tenders/${duplicate.tender_id}`}>
                      {labels.openTender}
                    </Link>
                  )}
                </Notice>
              )}
              <label className="rg-field" data-plain>
                {labels.fields.title}
                <input suppressHydrationWarning {...field("title")} maxLength={500} className={box} />
                {note("title", labels.titleEmpty)}
              </label>
              <div className="grid grid-cols-3 gap-3.5 max-sm:grid-cols-1">
                <label className="rg-field" data-plain>
                  {labels.fields.reference_no}
                  <input suppressHydrationWarning {...field("reference_no")} maxLength={100} className={cn(box, "font-mono")} />
                  {note("reference_no", labels.noId)}
                </label>
                <label className="rg-field" data-plain>
                  {labels.fields.estimated_cost} *
                  <input suppressHydrationWarning {...amount("estimated_cost")} required className={cn(box, "font-mono")} />
                  {note("estimated_cost", labels.needed)}
                </label>
                <label className="rg-field" data-plain>
                  {labels.fields.emd_amount}
                  <input suppressHydrationWarning {...amount("emd_amount")} className={cn(box, "font-mono")} />
                  {note("emd_amount", labels.notFound)}
                </label>
                <label className="rg-field" data-plain>
                  {labels.fields.bid_end}
                  <input suppressHydrationWarning {...field("bid_end")} type="datetime-local" className={box} />
                  {note("bid_end", labels.notFound)}
                </label>
                <label className="rg-field" data-plain>
                  {labels.fields.completion_months}
                  <input suppressHydrationWarning {...field("completion_months")} type="number" min={1} max={120} className={box} />
                  {note("completion_months", labels.notFound)}
                </label>
                <label className="rg-field" data-plain>
                  {labels.region}
                  <select suppressHydrationWarning value={region} disabled={reading || busy} data-ai={isRegion(result?.region) && region === result?.region}
                    onChange={(e) => setTyped((now) => ({ ...now, region: e.target.value }))} className={box}>
                    <option value="">{labels.regionNone}</option>
                    {REGIONS.map((name) => (
                      <option key={name} value={name}>
                        {regionNames[name]}
                      </option>
                    ))}
                  </select>
                  {!reading && isRegion(result?.region) && region === result?.region && (
                    <span className="text-[0.6875rem] font-medium text-accent-foreground">{labels.regionFound}</span>
                  )}
                </label>
              </div>
              <label className="rg-field" data-plain>
                {labels.division}
                <input suppressHydrationWarning readOnly value={office} className="rg-input" />
              </label>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <button type="button" disabled={busy} onClick={() => setAdding(true)} className="rg-btn2 h-10 px-4">
                  ‹ {labels.back}
                </button>
                {wait && <span className="ml-auto text-[0.75rem] text-muted-foreground">{wait}</span>}
                <button suppressHydrationWarning type="submit" disabled={!!wait || busy || !!duplicate} className="rg-btn h-10 px-[1.125rem]">
                  {busy ? labels.saving : labels.save}
                </button>
              </div>
            </>
          )}
        </div>

        {papers.length > 0 && (
          <aside className="rg-section min-w-0 flex-[1_1_18.875rem]">
            <div className="rg-head">
              <h2>{labels.added}</h2>
            </div>
            <ul>
              {papers.map((p) => (
                <PaperRow key={p.id} paper={p} reading={reading} disabled={busy} labels={labels} onToggle={(k) => toggle(p.id, k)} onRemove={() => remove(p.id)} />
              ))}
            </ul>
          </aside>
        )}
      </div>
    </form>
  );
}

/** One added file: its name, its pages and what it contains; "type" opens the choices. */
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
  const [open, setOpen] = useState(false);
  const excel = isExcel(file.name);
  const size = excel ? labels.items : info?.pages === 1 ? labels.onePage : info?.pages ? fill(labels.pages, { n: info.pages }) : null;
  const problem = !info
    ? null
    : !info.readable
      ? labels.unreadable
      : info.pages && info.scanned_pages === info.pages
        ? labels.allScanned
        : info.scanned_pages > 0
          ? fill(labels.someScanned, { n: info.scanned_pages, total: info.pages ?? 0 })
          : null;
  const choosing = !excel && !(reading && !info) && (open || !kinds.length);
  return (
    <li className="border-b border-[#e4e2dd] px-4 py-[0.6875rem] text-[0.8125rem] last:border-b-0">
      <b className="[overflow-wrap:anywhere]">{file.name}</b>
      <div className="flex flex-wrap gap-x-1 text-[0.75rem] text-muted-foreground">
        {reading && !info ? (
          labels.reading
        ) : (
          <>
            {size && <span>{size} ·</span>}
            <button type="button" disabled={disabled || excel} aria-expanded={choosing} title={excel ? undefined : labels.changeType} onClick={() => setOpen(!open)}
              className={excel ? "" : "cursor-pointer hover:underline"}>
              {kinds.length ? fill(labels.type, { kinds: kinds.map((k) => labels.papers[k]).join(", ") }) : <span className="font-semibold text-warning">{labels.chooseContents}</span>}
            </button>
          </>
        )}
        <button type="button" disabled={disabled} onClick={onRemove} aria-label={fill(labels.remove, { name: file.name })} className="rg-link ml-auto cursor-pointer">
          {labels.removeShort}
        </button>
      </div>
      {choosing && (
        <div role="group" aria-label={`${labels.contains}: ${file.name}`} className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1">
          {KINDS.map((k) => (
            <label key={k} className="flex items-center gap-1.5">
              <input type="checkbox" checked={kinds.includes(k)} disabled={disabled} onChange={() => onToggle(k)} className="size-4 accent-primary" />
              {labels.papers[k]}
            </label>
          ))}
        </div>
      )}
      {problem && <p className={info?.readable && info.scanned_pages !== info.pages ? "mt-1 text-[0.75rem] text-muted-foreground" : "mt-1 text-[0.75rem] font-semibold text-warning"}>{problem}</p>}
    </li>
  );
}

function Notice({ tone, children }: { tone: "amber" | "red"; children: ReactNode }) {
  return (
    <div role="alert" className={cn("rg-box", tone === "red" ? "rg-red" : "rg-amber")}>
      {children}
    </div>
  );
}
