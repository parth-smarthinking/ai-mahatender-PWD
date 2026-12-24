"use client";

import { AlertCircle, FileSpreadsheet, ListOrdered, Loader2, Lock, Trash2, Upload } from "lucide-react";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { useConfirm } from "@/components/confirm-dialog";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";

import { send } from "./send";

export type PricePanelLabels = {
  title: string;
  hint: string;
  items: string; // "{n} BOQ items"
  bidder: string;
  boq: string;
  total: string;
  notUploaded: string;
  upload: string;
  replace: string;
  remove: string;
  removeConfirm: string;
  rank: string;
  rankConfirm: string;
  failed: string;
};

export type PricePanelRow = {
  bidId: string;
  company: string;
  bidRef: string | null;
  total: string | null; // already formatted
  file: string | null;
};

/**
 * Before ranking: the qualified bidders, each with its priced BOQ (Excel) uploaded or not.
 * The officer uploads them, then ranks. The files are read by the backend and not kept.
 */
export function PricePanel({
  tenderId,
  rows,
  itemCount,
  blocker,
  canRank,
  canEdit,
  labels,
}: {
  tenderId: string;
  rows: PricePanelRow[];
  itemCount: number;
  blocker: string | null;
  canRank: boolean;
  canEdit: boolean;
  labels: PricePanelLabels;
}) {
  const router = useRouter();
  const ask = useConfirm();
  const [busy, setBusy] = useState<string | null>(null); // a bid id, or "rank"
  const [problem, setProblem] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const target = useRef<string | null>(null);

  async function run(key: string, path: string, init: RequestInit) {
    setBusy(key);
    setProblem(null);
    const error = await send(`/api/tenders/${tenderId}/price/${path}`, init, labels.failed);
    setBusy(null);
    if (error) setProblem(error);
    else router.refresh();
  }

  function pick(bidId: string) {
    target.current = bidId;
    input.current?.click();
  }

  async function upload(file: File | undefined) {
    const bidId = target.current;
    if (input.current) input.current.value = ""; // the same file can be chosen again
    if (!file || !bidId) return;
    const form = new FormData();
    form.append("file", file, file.name);
    await run(bidId, `bids/${bidId}/boq`, { method: "POST", body: form });
  }

  return (
    <Card>
      <CardContent className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h3 className="flex items-center gap-2 font-semibold">
              <FileSpreadsheet className="size-[18px] text-primary" aria-hidden />
              {labels.title}
            </h3>
            <p className="text-sm text-muted-foreground">{labels.hint}</p>
          </div>
          {itemCount > 0 && (
            <span className="rounded-full bg-muted px-2.5 py-1 text-xs font-semibold">
              {labels.items.replace("{n}", String(itemCount))}
            </span>
          )}
        </div>

        <input
          ref={input}
          type="file"
          accept=".xls,.xlsx,application/vnd.ms-excel,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          className="hidden"
          onChange={(e) => void upload(e.target.files?.[0])}
        />

        <div className="overflow-x-auto rounded-xl border">
          <table className="w-full min-w-[36rem] text-sm">
            <thead>
              <tr className="border-b bg-muted/50 text-left">
                <th scope="col" className="p-3 font-semibold">{labels.bidder}</th>
                <th scope="col" className="p-3 font-semibold">{labels.boq}</th>
                <th scope="col" className="p-3 text-right font-semibold">{labels.total}</th>
                {canEdit && <th scope="col" className="p-3" />}
              </tr>
            </thead>
            <tbody className="divide-y">
              {rows.map((row) => (
                <tr key={row.bidId}>
                  <td className="p-3">
                    <span className="block font-semibold">{row.company}</span>
                    {row.bidRef && <span className="block text-xs text-muted-foreground">{row.bidRef}</span>}
                  </td>
                  <td className="p-3 text-muted-foreground">
                    {row.file ?? (
                      <span className="inline-flex items-center gap-1.5">
                        <Lock className="size-3.5" aria-hidden />
                        {labels.notUploaded}
                      </span>
                    )}
                  </td>
                  <td className="figures p-3 text-right font-semibold">{row.total ?? "—"}</td>
                  {canEdit && (
                    <td className="p-3">
                      <span className="flex justify-end gap-1.5">
                        <Button type="button" size="sm" variant={row.file ? "outline" : "default"}
                          disabled={busy !== null} onClick={() => pick(row.bidId)}>
                          {busy === row.bidId ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Upload className="size-4" aria-hidden />}
                          {row.file ? labels.replace : labels.upload}
                        </Button>
                        {row.file && (
                          <Button type="button" size="sm" variant="ghost" aria-label={labels.remove} disabled={busy !== null}
                            onClick={async () => {
                              if (await ask({ title: labels.remove, message: labels.removeConfirm, action: labels.remove, danger: true })) void run(row.bidId, `bids/${row.bidId}/boq`, { method: "DELETE" });
                            }}>
                            <Trash2 className="size-4" aria-hidden />
                          </Button>
                        )}
                      </span>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {problem && (
          <p role="alert" className="flex items-start gap-2 rounded-xl bg-danger-soft p-3 text-sm text-danger">
            <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
            <span>{problem}</span>
          </p>
        )}

        {canEdit && (
          <div className="flex flex-wrap items-center justify-between gap-3 border-t pt-4">
            <p className="text-sm text-muted-foreground">{blocker ?? ""}</p>
            <Button type="button" size="lg" disabled={!canRank || busy !== null}
              onClick={async () => {
                if (await ask({ title: labels.rank, message: labels.rankConfirm, action: labels.rank })) void run("rank", "rank", { method: "POST" });
              }}>
              {busy === "rank" ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <ListOrdered className="size-5" aria-hidden />}
              {labels.rank}
            </Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
