"use client";

import { AlertCircle, FileText, Loader2, Plus, TriangleAlert, X } from "lucide-react";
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
import { saveFile } from "@/lib/save-file";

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
};

type Row = { role: string; name: string; designation: string };

/**
 * The officer types what the tender record does not hold (office, Envelope 1 opening date,
 * place) and who signs; the backend makes the PDF from the tender's results and it downloads
 * straight away. Nothing is stored.
 */
export function GenerateReportDialog({
  tenderId,
  preparedBy,
  draft,
  labels,
}: {
  tenderId: string;
  preparedBy: string;
  draft: boolean; // some bidder has no final result: the PDF will be a draft
  labels: GenerateReportLabels;
}) {
  const [open, setOpen] = useState(false);
  const [office, setOffice] = useState("");
  const [rows, setRows] = useState<Row[]>([
    { role: labels.roles.preparedBy, name: preparedBy, designation: "" },
    { role: labels.roles.member, name: "", designation: "" },
    { role: labels.roles.executiveEngineer, name: "", designation: "" },
  ]);
  const [opened, setOpened] = useState("");
  const [place, setPlace] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const filled = rows.filter((r) => r.name.trim());
  const update = (i: number, patch: Partial<Row>) => setRows(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)));

  async function create() {
    if (!office.trim()) return setProblem(labels.needOffice);
    if (filled.length === 0) return setProblem(labels.needName);
    setProblem(null);
    setPending(true);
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
      setPending(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="lg">
          <FileText className="size-5" aria-hidden />
          {labels.generate}
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{labels.title}</DialogTitle>
          <DialogDescription>{labels.intro}</DialogDescription>
        </DialogHeader>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            void create();
          }}
          className="space-y-5"
        >

          {draft && (
            <p className="flex items-start gap-2 rounded-xl bg-warning-soft p-3 text-sm text-warning">
              <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
              {labels.draftNote}
            </p>
          )}

          <div className="space-y-1.5">
            <Label htmlFor="report-office">{labels.office}</Label>
            <Input id="report-office" required maxLength={200} value={office}
              placeholder={labels.officePlaceholder} onChange={(e) => setOffice(e.target.value)} className="h-11" />
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="report-opened">{labels.openedOn}</Label>
              <Input id="report-opened" type="date" value={opened}
                onChange={(e) => setOpened(e.target.value)} className="h-11" />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="report-place">{labels.place}</Label>
              <Input id="report-place" maxLength={100} value={place}
                onChange={(e) => setPlace(e.target.value)} className="h-11" />
            </div>
          </div>

          <fieldset className="space-y-2">
            <legend className="mb-1 text-sm font-semibold">{labels.signOff}</legend>
            {rows.map((row, i) => (
              <div key={i} className="grid items-center gap-2 sm:grid-cols-[1fr_1fr_1fr_auto]">
                <Input aria-label={labels.role} placeholder={labels.role} maxLength={120} value={row.role}
                  onChange={(e) => update(i, { role: e.target.value })} className="h-10" />
                <Input aria-label={labels.name} placeholder={labels.name} maxLength={120} value={row.name}
                  onChange={(e) => update(i, { name: e.target.value })} className="h-10" />
                <Input aria-label={labels.designation} placeholder={labels.designation} maxLength={120} value={row.designation}
                  onChange={(e) => update(i, { designation: e.target.value })} className="h-10" />
                <Button type="button" variant="ghost" size="sm" aria-label={labels.remove}
                  onClick={() => setRows(rows.filter((_, j) => j !== i))}>
                  <X className="size-4" aria-hidden />
                </Button>
              </div>
            ))}
            {rows.length < 10 && (
              <Button type="button" variant="outline" size="sm"
                onClick={() => setRows([...rows, { role: labels.roles.member, name: "", designation: "" }])}>
                <Plus className="size-4" aria-hidden />
                {labels.addPerson}
              </Button>
            )}
          </fieldset>

          {problem && (
            <p role="alert" className="flex items-start gap-2 rounded-xl bg-danger-soft p-3 text-sm text-danger">
              <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
              <span>{problem}</span>
            </p>
          )}

          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setOpen(false)}>{labels.cancel}</Button>
            <Button type="submit" disabled={pending}>
              {pending ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <FileText className="size-5" aria-hidden />}
              {labels.create}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
