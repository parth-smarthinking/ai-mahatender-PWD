"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { saveFile } from "@/lib/save-file";

import { Icon, type IconName } from "./icon";
import { PaperDialog } from "./paper-dialog";
import { send } from "./send";

export type PriceDialogLabels = {
  download: string;
  downloadHint: string;
  downloadTitle: string;
  downloadIntro: string;
  office: string;
  officePlaceholder: string;
  authority: string;
  authorityPlaceholder: string;
  needOffice: string;
  create: string;
  reopen: string;
  reopenHint: string;
  reopenTitle: string;
  reopenIntro: string;
  reopenNote: string;
  reason: string;
  needReason: string;
  reopenConfirm: string;
  cancel: string;
  close: string;
  failed: string;
};

function Problem({ text }: { text: string | null }) {
  if (!text) return null;
  return (
    <p role="alert" className="pk-note pk-note-red">
      <Icon name="alert" /> <span>{text}</span>
    </p>
  );
}

/** Makes the comparative statement (Excel) and saves it. It is not stored anywhere. */
export function ComparativeDialog({
  tenderId,
  office: suggested,
  fileLine,
  blocked,
  trigger,
  labels,
}: {
  tenderId: string;
  office: string; // whose name the sheet begins with, if known
  fileLine: string; // "Comparative-Statement-….xlsx · 64 items · 3 bidders"
  blocked?: string | null; // why it can't be made now
  trigger?: { text: string; icon: IconName; size?: number; className: string };
  labels: PriceDialogLabels;
}) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [office, setOffice] = useState(suggested);
  const [authority, setAuthority] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  async function create() {
    if (!office.trim()) return setProblem(labels.needOffice);
    setBusy(true);
    setProblem(null);
    try {
      const res = await fetch(`/api/tenders/${tenderId}/price/comparative`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ office: office.trim(), authority: authority.trim() }),
      });
      if (!res.ok) {
        const data = (await res.json().catch(() => ({}))) as { detail?: unknown };
        return setProblem(typeof data.detail === "string" ? `${labels.failed} ${data.detail}` : labels.failed);
      }
      saveFile(await res.blob(), res.headers.get("content-disposition"), "Comparative-Statement.xlsx");
      setOpen(false);
      router.refresh(); // the step is done
    } catch {
      setProblem(labels.failed);
    } finally {
      setBusy(false);
    }
  }

  return (
    <PaperDialog open={open} onOpenChange={setOpen} icon="download" tile="pk-icon-gold" title={labels.downloadTitle} text={labels.downloadIntro}
      close={labels.close} cancel={labels.cancel} busy={busy} onSubmit={() => void create()}
      action={<><Icon name="download" /> {labels.create}</>}
      trigger={
        <button suppressHydrationWarning type="button" disabled={!!blocked} title={blocked ?? labels.downloadHint} className={trigger?.className ?? "pk-btn"}>
          <Icon name={trigger?.icon ?? "download"} size={trigger?.size} /> {trigger?.text ?? labels.download}
        </button>
      }>
      <label className="pk-label">
        {labels.office}
        <input required maxLength={200} value={office} placeholder={labels.officePlaceholder} onChange={(e) => setOffice(e.target.value)} className="pk-input h-11" />
      </label>
      <label className="pk-label">
        {labels.authority}
        <input maxLength={200} value={authority} placeholder={labels.authorityPlaceholder} onChange={(e) => setAuthority(e.target.value)} className="pk-input h-11" />
      </label>
      <div className="flex items-center gap-2.5 rounded-[0.75rem] bg-info-soft px-3.5 py-3 text-[0.78125rem] text-info">
        <Icon name="sheet" /> <span className="min-w-0 [overflow-wrap:anywhere]">{fileLine}</span>
      </div>
      <Problem text={problem} />
    </PaperDialog>
  );
}

/** Removes the ranking, with a reason that is kept, so that a priced BOQ can be changed. */
export function ReopenDialog({ tenderId, labels }: { tenderId: string; labels: PriceDialogLabels }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  async function reopen() {
    if (reason.trim().length < 3) return setProblem(labels.needReason);
    setBusy(true);
    setProblem(null);
    const error = await send(
      `/api/tenders/${tenderId}/price/reopen`,
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ reason: reason.trim() }) },
      labels.failed,
    );
    setBusy(false);
    if (error) return setProblem(error);
    setOpen(false);
    router.refresh();
  }

  return (
    <PaperDialog open={open} onOpenChange={setOpen} icon="again" tile="pr-iconRed" title={labels.reopenTitle} text={labels.reopenIntro}
      close={labels.close} cancel={labels.cancel} busy={busy} danger onSubmit={() => void reopen()}
      action={<><Icon name="again" /> {labels.reopenConfirm}</>}
      trigger={
        <button suppressHydrationWarning type="button" title={labels.reopenHint} className="pk-btn2 h-[2.625rem]">
          <Icon name="again" /> {labels.reopen}
        </button>
      }>
      <label className="pk-label">
        {labels.reason}
        <textarea required maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} className="pk-input h-[6.875rem] resize-none leading-[1.5]" />
      </label>
      <div className="pk-note pk-note-warn">
        <Icon name="warning" /> <span>{labels.reopenNote}</span>
      </div>
      <Problem text={problem} />
    </PaperDialog>
  );
}
