"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { useConfirm } from "@/components/confirm-dialog";
import { cn } from "@/lib/utils";

import { Icon } from "./icon";
import { send } from "./send";

export type PricePanelLabels = {
  title: string;
  hint: string;
  bidder: string;
  boq: string;
  total: string;
  notUploaded: string;
  upload: string;
  replace: string;
  working: string;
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

const small = "px-3.5 text-[0.78125rem]";

/**
 * Before ranking: the qualified bidders, each with its priced BOQ (Excel) uploaded or not.
 * The officer uploads them, then ranks. The files are read by the backend and not kept.
 */
export function PricePanel({
  tenderId,
  rows,
  items,
  nobody,
  blocker,
  canRank,
  canEdit,
  labels,
}: {
  tenderId: string;
  rows: PricePanelRow[];
  items: string | null; // "118 BOQ items"; null: no BOQ yet
  nobody: string; // shown when there is no qualified bidder (yet)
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

  async function remove(bidId: string) {
    const yes = await ask({ title: labels.remove, message: labels.removeConfirm, action: labels.remove, danger: true });
    if (yes) await run(bidId, `bids/${bidId}/boq`, { method: "DELETE" });
  }

  async function rank() {
    if (await ask({ title: labels.rank, message: labels.rankConfirm, action: labels.rank })) await run("rank", "rank", { method: "POST" });
  }

  return (
    <section aria-labelledby="boqs" className="pk-card flex flex-col gap-4 px-[1.375rem] py-5">
      <div className="flex flex-wrap items-start gap-3 sm:flex-nowrap">
        <span className="pk-icon pr-icon pk-icon-green">
          <Icon name="sheet" size={1.125} />
        </span>
        <div className="min-w-0 flex-[1_1_12rem]">
          <h3 id="boqs" className="text-[1rem] font-bold tracking-normal">{labels.title}</h3>
          <p className="mt-1 text-[0.8125rem] leading-[1.5] text-muted-foreground">{labels.hint}</p>
        </div>
        {items && <span className="pk-chip pr-chip pk-grey h-[1.625rem] normal-case">{items}</span>}
      </div>

      <input ref={input} type="file" className="hidden" tabIndex={-1} aria-hidden
        accept=".xls,.xlsx,application/vnd.ms-excel,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        onChange={(e) => void upload(e.target.files?.[0])} />

      <div className="overflow-x-auto rounded-[0.875rem] border">
        <table className={cn("pk-table", canEdit ? "min-w-[42rem]" : "min-w-[30rem]")}>
          <thead>
            <tr>
              <th scope="col">{labels.bidder}</th>
              <th scope="col">{labels.boq}</th>
              <th scope="col" className="text-right">{labels.total}</th>
              {canEdit && <td className="w-[13.625rem] border-b border-[#cfe0d9] bg-[#e9f0ed]" />}
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && (
              <tr>
                <td colSpan={canEdit ? 4 : 3}>
                  <span className="inline-flex items-center gap-1.5 text-[#8a877f]">
                    <Icon name="lock" size={0.875} /> {nobody}
                  </span>
                </td>
              </tr>
            )}
            {rows.map((row) => (
              <tr key={row.bidId} className={row.file ? undefined : "bg-[#fbf8f0]"} aria-busy={busy === row.bidId}>
                <td>
                  <b className="block">{row.company}</b>
                  {row.bidRef && <span className="font-mono text-[0.71875rem] text-[#8a877f]">{row.bidRef}</span>}
                </td>
                <td>
                  {row.file ? (
                    <span className="inline-flex items-center gap-1.5 text-success [overflow-wrap:anywhere]">
                      <Icon name="sheet" size={0.9375} /> {row.file}
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1.5 text-[#8a877f]">
                      <Icon name="lock" size={0.875} /> {labels.notUploaded}
                    </span>
                  )}
                </td>
                <td className={cn("text-right font-mono", row.total ? "font-bold" : "text-[#8a877f]")}>{row.total ?? "—"}</td>
                {canEdit && (
                  <td>
                    <span className="flex justify-end gap-1.5">
                      <button suppressHydrationWarning type="button" disabled={busy !== null} onClick={() => pick(row.bidId)}
                        aria-label={`${row.file ? labels.replace : labels.upload}: ${row.company}`}
                        className={cn(row.file ? "pk-btn2 h-9" : "pk-btn h-[2.125rem]", small)}>
                        <Icon name="upload" size={0.875} /> {busy === row.bidId ? labels.working : row.file ? labels.replace : labels.upload}
                      </button>
                      {row.file && (
                        <button suppressHydrationWarning type="button" disabled={busy !== null} onClick={() => void remove(row.bidId)}
                          title={labels.remove} aria-label={`${labels.remove}: ${row.company}`} className={cn("pk-btn2 h-9", small, "px-2.5 text-danger")}>
                          <Icon name="bin" size={0.875} />
                        </button>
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
        <p role="alert" className="pk-note pk-note-red">
          <Icon name="alert" /> <span>{problem}</span>
        </p>
      )}

      {canEdit && (
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#e4e2dd] pt-4">
          <span className="flex items-center gap-1.5 text-[0.8125rem] text-warning">
            {blocker && (
              <>
                <Icon name="alert" size={0.9375} /> {blocker}
              </>
            )}
          </span>
          <button suppressHydrationWarning type="button" disabled={!canRank || busy !== null} onClick={() => void rank()} className="pk-btn pr-rankButton">
            <Icon name="rank" /> {busy === "rank" ? labels.working : labels.rank}
          </button>
        </div>
      )}
    </section>
  );
}
