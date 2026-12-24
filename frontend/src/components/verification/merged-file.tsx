"use client";

import { AlertCircle, AlertTriangle, CircleCheck, Files, Loader2, Plus, Save, Sparkles, Trash2 } from "lucide-react";
import { startTransition, useActionState, useState } from "react";

import { useConfirm } from "@/components/confirm-dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { findParts, saveParts, type ActionState } from "@/lib/evaluation-actions";
import { fill } from "@/lib/format";
import { pageList } from "@/lib/page-list";
import { cn } from "@/lib/utils";

interface Part {
  type: string;
  from: number;
  to: number;
  title: string; // what the AI read on the page
}

interface Row {
  id: number;
  type: string;
  from: string;
  to: string;
  title: string;
}

/**
 * One uploaded PDF with many documents: the file on one side, the page ranges on the other.
 * The AI can suggest the ranges; only what the officer saves is used.
 */
export function MergedFile({
  fields,
  pages,
  saved,
  found,
  unread,
  finding,
  failed,
  waiting,
  canFind,
  options,
  labels,
  errors,
}: {
  fields: Record<string, string>;
  pages: number;
  saved: Part[];
  found: Part[];
  unread: number[];
  finding: boolean;
  failed: boolean;
  waiting: boolean; // its documents are being read
  canFind: boolean;
  options: { value: string; label: string }[];
  labels: Record<
    | "open" | "edit" | "close" | "hint" | "type" | "from" | "to" | "choose" | "addRow" | "remove" | "save" | "saving"
    | "oneFile" | "oneFileConfirm" | "leftOut" | "all" | "badRow" | "twice" | "find" | "findConfirm" | "finding"
    | "findFailed" | "found" | "unread" | "wait" | "firstPages",
    string
  >;
  errors: Record<NonNullable<ActionState["error"]>, string>;
}) {
  const suggested = saved.length === 0 && found.length > 0;
  const start = saved.length > 0 ? saved : found;
  const [open, setOpen] = useState(suggested);
  const [page, setPage] = useState(1);
  const [rows, setRows] = useState<Row[]>(() =>
    start.length > 0
      ? start.map((p, id) => ({ ...p, id, from: String(p.from), to: String(p.to) }))
      : [{ id: 0, type: "", from: "1", to: "", title: "" }],
  );
  const [state, save, saving] = useActionState(saveParts, {});
  const [findState, find, starting] = useActionState(findParts, {});
  const [tried, setTried] = useState(false);
  const ask = useConfirm();

  const valid = (row: Row) => {
    const [a, b] = [Number(row.from), Number(row.to)];
    return row.type !== "" && Number.isInteger(a) && Number.isInteger(b) && a >= 1 && a <= b && b <= pages;
  };
  const keys = rows.map((row) => `${row.type}:${Number(row.from)}:${Number(row.to)}`);
  const problem = rows.length === 0 || !rows.every(valid) ? fill(labels.badRow, { n: pages })
    : new Set(keys).size !== keys.length ? labels.twice : null;
  const covered = new Set<number>();
  for (const row of rows.filter(valid)) for (let n = Number(row.from); n <= Number(row.to); n++) covered.add(n);
  const left = Array.from({ length: pages }, (_, i) => i + 1).filter((n) => !covered.has(n));

  const change = (id: number, values: Partial<Row>) =>
    setRows((old) => old.map((row) => (row.id === id ? { ...row, ...values } : row)));

  function add() {
    const next = Math.min(pages, Math.max(0, ...rows.map((row) => Number(row.to) || 0)) + 1);
    setRows((old) => [...old, { id: Math.max(-1, ...old.map((r) => r.id)) + 1, type: "", from: String(next), to: "", title: "" }]);
    setPage(next);
  }

  function send(list: Row[]) {
    const form = new FormData();
    for (const [name, value] of Object.entries(fields)) form.set(name, value);
    for (const row of list) {
      form.append("type", row.type);
      form.append("from", row.from);
      form.append("to", row.to);
    }
    startTransition(() => save(form));
  }

  async function startFinding() {
    if (!(await ask({ title: labels.find, message: labels.findConfirm, action: labels.find }))) return;
    const form = new FormData();
    for (const [name, value] of Object.entries(fields)) form.set(name, value);
    startTransition(() => find(form));
  }

  const refused = state.error ? state : findState;
  return (
    <div>
      <Button type="button" variant="outline" size="sm" onClick={() => setOpen(!open)} aria-expanded={open}>
        <Files className="size-4" aria-hidden />
        {open ? labels.close : saved.length > 0 ? labels.edit : labels.open}
      </Button>
      {open && (
        <div className="mt-3 grid gap-4 rounded-2xl border bg-muted/30 p-4 xl:grid-cols-2">
          <div className="min-w-0 space-y-4">
            <p className="text-[15px]">{labels.hint}</p>
            {canFind && saved.length === 0 && (
              <div className="space-y-1">
                <Button type="button" variant="outline" disabled={finding || starting || waiting} onClick={startFinding}>
                  {finding || starting ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <Sparkles className="size-5" aria-hidden />}
                  {finding ? labels.finding : labels.find}
                </Button>
                <p className="text-sm text-muted-foreground">{labels.firstPages}</p>
              </div>
            )}
            {failed && <p role="alert" className="rounded-xl bg-danger-soft p-3 text-sm text-danger">{labels.findFailed}</p>}
            {suggested && (
              <p className="flex items-start gap-2 rounded-xl bg-info-soft p-3 text-sm text-info">
                <Sparkles className="mt-0.5 size-4 shrink-0" aria-hidden />{labels.found}
              </p>
            )}
            {unread.length > 0 && (
              <p className="text-sm text-warning">{fill(labels.unread, { list: pageList(unread) })}</p>
            )}
            <ul className="space-y-3">
              {rows.map((row) => (
                <li key={row.id} className={cn("grid grid-cols-[1fr_5rem_5rem_auto] items-end gap-2", tried && !valid(row) && "rounded-lg ring-2 ring-warning")}>
                  <label className="min-w-0 space-y-1 text-sm">
                    <span className="block truncate text-muted-foreground">{row.title ? `“${row.title}”` : labels.type}</span>
                    <select suppressHydrationWarning value={row.type} aria-label={labels.type} onChange={(e) => change(row.id, { type: e.target.value })}
                      className="h-10 w-full rounded-md border bg-card px-2 text-sm">
                      <option value="">{labels.choose}</option>
                      {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                    </select>
                  </label>
                  {(["from", "to"] as const).map((name) => (
                    <label key={name} className="space-y-1 text-sm">
                      <span className="block truncate text-muted-foreground">{labels[name]}</span>
                      <Input type="number" min={1} max={pages} value={row[name]} className="h-10"
                        onChange={(e) => change(row.id, { [name]: e.target.value })}
                        onFocus={() => Number(row[name]) >= 1 && setPage(Math.min(pages, Number(row[name])))} />
                    </label>
                  ))}
                  <Button type="button" variant="ghost" size="sm" className="h-10" aria-label={labels.remove}
                    onClick={() => setRows((old) => old.filter((r) => r.id !== row.id))}>
                    <Trash2 className="size-4" aria-hidden />
                  </Button>
                </li>
              ))}
            </ul>
            <Button type="button" variant="outline" size="sm" onClick={add}>
              <Plus className="size-4" aria-hidden />{labels.addRow}
            </Button>
            <p className={cn("flex items-start gap-2 text-sm", left.length > 0 ? "text-warning" : "text-success")}>
              {left.length > 0 ? <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden /> : <CircleCheck className="mt-0.5 size-4 shrink-0" aria-hidden />}
              {left.length > 0 ? fill(labels.leftOut, { list: pageList(left) }) : labels.all}
            </p>
            {tried && problem && <p role="alert" className="text-sm font-medium text-warning">{problem}</p>}
            {waiting && <p className="text-sm text-muted-foreground">{labels.wait}</p>}
            {refused.error && (
              <p role="alert" className="flex items-start gap-2 rounded-xl bg-danger-soft p-3 text-sm text-danger">
                <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
                <span>{errors[refused.error]} {refused.detail}</span>
              </p>
            )}
            <div className="flex flex-wrap gap-3">
              <Button type="button" disabled={saving || waiting || finding}
                onClick={() => { setTried(true); if (!problem) send(rows); }}>
                {saving ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <Save className="size-5" aria-hidden />}
                {saving ? labels.saving : labels.save}
              </Button>
              {saved.length > 0 && (
                <Button type="button" variant="ghost" disabled={saving || waiting}
                  onClick={async () => {
                    if (await ask({ title: labels.oneFile, message: labels.oneFileConfirm, action: labels.oneFile, danger: true })) send([]);
                  }}>
                  {labels.oneFile}
                </Button>
              )}
            </div>
          </div>
          <iframe key={page} title={labels.open} src={`/api/documents/${fields.document_id}/download?view=1#page=${page}`}
            className="h-[36rem] w-full rounded-xl border bg-card" />
        </div>
      )}
    </div>
  );
}
