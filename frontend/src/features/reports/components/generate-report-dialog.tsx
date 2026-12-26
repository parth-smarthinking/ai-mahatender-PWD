"use client";

import { useState, type ReactNode } from "react";

import { Icon } from "@/features/pricing/components/icon";
import { PaperDialog } from "@/features/pricing/components/paper-dialog";
import { saveFile } from "@/lib/save-file";

import "@/features/pricing/components/pricing.css";

export type GenerateReportLabels = {
  generate: string;
  title: string;
  intro: string;
  draftNote: string;
  office: string;
  officePlaceholder: string;
  openedOn: string;
  place: string;
  signOff: string;
  role: string;
  name: string;
  designation: string;
  addPerson: string;
  remove: string;
  roles: { preparedBy: string; member: string; executiveEngineer: string };
  needOffice: string;
  needName: string;
  failed: string;
  create: string;
  cancel: string;
  close: string;
};

type Row = { role: string; name: string; designation: string };

/**
 * The button that makes the technical evaluation report, with its pop-up. The officer types
 * what the tender record does not hold (office, Envelope 1 opening date, place) and who signs;
 * the backend makes the PDF from the tender's results and it downloads straight away. Nothing
 * is stored.
 */
export function ReportButton({
  tenderId,
  preparedBy,
  draft,
  labels,
  office: suggested = "",
  className = "pk-btn",
  children,
}: {
  tenderId: string;
  preparedBy: string;
  draft: boolean; // some bidder has no final result: the PDF will be a draft
  labels: GenerateReportLabels;
  office?: string; // the officer's own office, to begin with
  className?: string;
  children?: ReactNode; // what the button shows; else "Generate report"
}) {
  const [open, setOpen] = useState(false);
  const [office, setOffice] = useState(suggested);
  const [rows, setRows] = useState<Row[]>([
    { role: labels.roles.preparedBy, name: preparedBy, designation: "" },
    { role: labels.roles.member, name: "", designation: "" },
    { role: labels.roles.executiveEngineer, name: "", designation: "" },
  ]);
  const [opened, setOpened] = useState("");
  const [place, setPlace] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const filled = rows.filter((r) => r.name.trim());
  const update = (i: number, patch: Partial<Row>) => setRows(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)));

  async function create() {
    if (!office.trim()) return setProblem(labels.needOffice);
    if (filled.length === 0) return setProblem(labels.needName);
    setProblem(null);
    setBusy(true);
    try {
      const res = await fetch(`/api/tenders/${tenderId}/report`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          office: office.trim(),
          envelope_opened_on: opened || null,
          place: place.trim() || null,
          signatories: filled.map((r) => ({ ...r, role: r.role.trim() || labels.roles.member })),
        }),
      });
      if (!res.ok) {
        const data = (await res.json().catch(() => ({}))) as { detail?: unknown };
        return setProblem(typeof data.detail === "string" ? `${labels.failed} ${data.detail}` : labels.failed);
      }
      saveFile(await res.blob(), res.headers.get("content-disposition"), "Technical-Evaluation-Report.pdf");
      setOpen(false);
    } catch {
      setProblem(labels.failed);
    } finally {
      setBusy(false);
    }
  }

  return (
    <PaperDialog wide open={open} onOpenChange={setOpen} icon="clipboard" tile="pk-icon-teal" title={labels.title} text={labels.intro}
      close={labels.close} cancel={labels.cancel} busy={busy} onSubmit={() => void create()}
      action={<><Icon name="download" /> {labels.create}</>}
      trigger={
        <button suppressHydrationWarning type="button" className={className}>
          {children ?? labels.generate}
        </button>
      }>
      {draft && (
        <p className="pk-note pk-note-warn">
          <Icon name="warning" /> <span>{labels.draftNote}</span>
        </p>
      )}
      <label className="pk-label">
        {labels.office}
        <input required maxLength={200} value={office} placeholder={labels.officePlaceholder} onChange={(e) => setOffice(e.target.value)} className="pk-input h-11" />
      </label>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="pk-label">
          {labels.openedOn}
          <input type="date" value={opened} onChange={(e) => setOpened(e.target.value)} className="pk-input h-11" />
        </label>
        <label className="pk-label">
          {labels.place}
          <input maxLength={100} value={place} onChange={(e) => setPlace(e.target.value)} className="pk-input h-11" />
        </label>
      </div>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1.5 text-[0.8125rem] font-semibold">{labels.signOff}</legend>
        {rows.map((row, i) => (
          <div key={i} className="grid grid-cols-[1fr_auto] items-center gap-2 sm:grid-cols-[1fr_1fr_1fr_auto]">
            {(["role", "name", "designation"] as const).map((field) => (
              <input key={field} aria-label={labels[field]} placeholder={labels[field]} maxLength={120} value={row[field]}
                onChange={(e) => update(i, { [field]: e.target.value })} className="pk-input col-start-1 sm:col-start-auto" />
            ))}
            <button type="button" aria-label={`${labels.remove}: ${row.name || row.role}`} title={labels.remove} onClick={() => setRows(rows.filter((_, j) => j !== i))}
              className="col-start-2 row-start-1 cursor-pointer p-1 text-[#8a877f] hover:text-danger sm:col-start-auto sm:row-start-auto">
              <Icon name="close" size={1.125} />
            </button>
          </div>
        ))}
        {rows.length < 10 && (
          <button type="button" onClick={() => setRows([...rows, { role: labels.roles.member, name: "", designation: "" }])}
            className="pk-btn2 h-9 self-start px-3.5 text-[0.78125rem]">
            {labels.addPerson}
          </button>
        )}
      </fieldset>
      {problem && (
        <p role="alert" className="pk-note pk-note-red">
          <Icon name="alert" /> <span>{problem}</span>
        </p>
      )}
    </PaperDialog>
  );
}
