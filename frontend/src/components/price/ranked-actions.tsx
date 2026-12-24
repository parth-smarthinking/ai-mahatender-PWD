"use client";

import { AlertCircle, Download, Loader2, LockOpen } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

import { save, send } from "./send";

export type RankedActionsLabels = {
  download: string;
  downloadTitle: string;
  downloadIntro: string;
  office: string;
  officePlaceholder: string;
  authority: string;
  authorityPlaceholder: string;
  needOffice: string;
  create: string;
  reopen: string;
  reopenTitle: string;
  reopenIntro: string;
  reason: string;
  needReason: string;
  reopenConfirm: string;
  cancel: string;
  failed: string;
};

function Problem({ text }: { text: string | null }) {
  if (!text) return null;
  return (
    <p role="alert" className="flex items-start gap-2 rounded-xl bg-danger-soft p-3 text-sm text-danger">
      <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
      <span>{text}</span>
    </p>
  );
}

/** After ranking: download the comparative statement (Excel, not stored), or re-open the prices. */
export function RankedActions({
  tenderId,
  canDownload,
  labels,
}: {
  tenderId: string;
  canDownload: boolean; // false when the ranking is out of date
  labels: RankedActionsLabels;
}) {
  return (
    <div className="flex flex-col gap-2">
      {canDownload && <DownloadDialog tenderId={tenderId} labels={labels} />}
      <ReopenDialog tenderId={tenderId} labels={labels} />
    </div>
  );
}

function DownloadDialog({ tenderId, labels }: { tenderId: string; labels: RankedActionsLabels }) {
  const [open, setOpen] = useState(false);
  const [office, setOffice] = useState("");
  const [authority, setAuthority] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function create() {
    if (!office.trim()) return setProblem(labels.needOffice);
    setProblem(null);
    setPending(true);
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
      save(await res.blob(), res.headers.get("content-disposition"), "Comparative-Statement.xlsx");
      setOpen(false);
    } catch {
      setProblem(labels.failed);
    } finally {
      setPending(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button className="w-full">
          <Download className="size-4" aria-hidden />
          {labels.download}
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{labels.downloadTitle}</DialogTitle>
          <DialogDescription>{labels.downloadIntro}</DialogDescription>
        </DialogHeader>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void create();
          }}
          className="space-y-4"
        >
          <div className="space-y-1.5">
            <Label htmlFor="cs-office">{labels.office}</Label>
            <Input id="cs-office" required maxLength={200} value={office} placeholder={labels.officePlaceholder}
              onChange={(e) => setOffice(e.target.value)} className="h-11" />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="cs-authority">{labels.authority}</Label>
            <Input id="cs-authority" maxLength={200} value={authority} placeholder={labels.authorityPlaceholder}
              onChange={(e) => setAuthority(e.target.value)} className="h-11" />
          </div>
          <Problem text={problem} />
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setOpen(false)}>{labels.cancel}</Button>
            <Button type="submit" disabled={pending}>
              {pending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Download className="size-4" aria-hidden />}
              {labels.create}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function ReopenDialog({ tenderId, labels }: { tenderId: string; labels: RankedActionsLabels }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function reopen() {
    if (reason.trim().length < 3) return setProblem(labels.needReason);
    setProblem(null);
    setPending(true);
    const error = await send(
      `/api/tenders/${tenderId}/price/reopen`,
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ reason: reason.trim() }) },
      labels.failed,
    );
    setPending(false);
    if (error) return setProblem(error);
    setOpen(false);
    setReason("");
    router.refresh();
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="outline" className="w-full">
          <LockOpen className="size-4" aria-hidden />
          {labels.reopen}
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{labels.reopenTitle}</DialogTitle>
          <DialogDescription>{labels.reopenIntro}</DialogDescription>
        </DialogHeader>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void reopen();
          }}
          className="space-y-4"
        >
          <div className="space-y-1.5">
            <Label htmlFor="price-reason">{labels.reason}</Label>
            <Textarea id="price-reason" required minLength={3} maxLength={500} rows={3} value={reason}
              onChange={(e) => setReason(e.target.value)} />
          </div>
          <Problem text={problem} />
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setOpen(false)}>{labels.cancel}</Button>
            <Button type="submit" variant="destructive" disabled={pending}>
              {pending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <LockOpen className="size-4" aria-hidden />}
              {labels.reopenConfirm}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
