"use client";

import Link from "next/link";
import { useState } from "react";

import { initialsOf, RoundTag, type TagColour } from "@/components/register";
import type { Dictionary } from "@/i18n/dictionaries";
import { fill } from "@/lib/format";
import { cn } from "@/lib/utils";

export type CheckMark = "met" | "unclear" | "notMet" | "unchecked";

export interface BidderRow {
  id: string;
  href: string;
  name: string;
  bidId: string | null;
  files: string[];
  marks: CheckMark[]; // one for each requirement of the checklist, in its order
  checked: string; // "5 met · 1 not met · 2 unclear"
  /** The step in hand, 1 to 4; 5 when all are done; 0 for a bid that was withdrawn. */
  step: number;
  stepText: string;
  state: keyof Dictionary["bidders"]["state"];
  action: "viewReport" | "continue" | "rerun" | "open";
}

const looks = {
  green: { line: "#1e7b45", tile: "border-[#a8d5b9] bg-[#e6f4ec] text-[#155c33]", tag: "green" },
  amber: { line: "#c98a12", tile: "border-[#ebcb8b] bg-[#fff3dc] text-[#7a4d00]", tag: "amber" },
  teal: { line: "#2c6e68", tile: "border-[#a9cbc7] bg-[#e6efeb] text-[#1f4f4b]", tag: "teal" },
  red: { line: "#b3261e", tile: "border-[#edb4b0] bg-[#fbe9e8] text-[#9a1f18]", tag: "red" },
  grey: { line: "#d9d7d1", tile: "border-[#c9c6bf] bg-[#edece9] text-[#3a3935]", tag: "grey" },
} satisfies Record<string, { line: string; tile: string; tag: TagColour }>;

const lookOf: Record<BidderRow["state"], keyof typeof looks> = {
  qualified: "green",
  disqualified: "red",
  shortfall: "amber",
  clarification_requested: "amber",
  under_evaluation: "teal",
  withdrawn: "grey",
};

export const markColour: Record<CheckMark, string> = { met: "#1e7b45", unclear: "#c98a12", notMet: "#b3261e", unchecked: "#d9d7d1" };

/** The four steps as small circles: done with a tick, the one in hand filled, the rest empty. */
function Steps({ step, names }: { step: number; names: string[] }) {
  return (
    <span className="flex items-center gap-0.5">
      {names.map((name, i) => {
        const done = i + 1 < step;
        const now = i + 1 === step;
        return (
          <span key={name} className={cn("flex items-center gap-0.5", i > 0 && "flex-1")}>
            {i > 0 && <span className="h-0.5 flex-1" style={{ background: i < step ? "#1e7b45" : "#d9d7d1" }} />}
            <span
              title={name}
              className={cn(
                "inline-flex size-5 items-center justify-center rounded-full border-[1.5px] text-[0.625rem] font-bold",
                done ? "border-[#1e7b45] bg-[#1e7b45] text-white" : now ? "border-primary bg-primary text-white" : "border-[#c9c6bf] text-[#73706a]",
              )}
            >
              {done ? "✓" : i + 1}
            </span>
          </span>
        );
      })}
    </span>
  );
}

/** The bidders of a tender with a search box and a list of the states that occur. */
export function BidderList({ rows, range, dict }: { rows: BidderRow[]; range: string; dict: Dictionary["bidders"] }) {
  const b = dict;
  const [query, setQuery] = useState("");
  const [state, setState] = useState("");
  const words = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const matched = rows.filter((row) => {
    const text = [row.name, row.bidId ?? "", ...row.files].join(" ").toLowerCase();
    return words.every((word) => text.includes(word));
  });
  const shown = state ? matched.filter((row) => row.state === state) : matched;
  const states = (Object.keys(b.state) as BidderRow["state"][]).filter((name) => rows.some((row) => row.state === name));
  const names = [b.steps.upload, b.steps.checklist, b.steps.signatures, b.steps.results];

  return (
    <>
      <div role="search" className="flex flex-wrap items-center gap-2.5 border-b border-[#cfe0d9] bg-accent px-4 py-3">
        <label className="relative block flex-[2_1_17.5rem]">
          <span className="absolute top-[0.5625rem] left-[0.6875rem] text-[#8a877f]" aria-hidden>
            <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
              <circle cx="11" cy="11" r="8" />
              <path d="m21 21-4.3-4.3" />
            </svg>
          </span>
          <input suppressHydrationWarning value={query} onChange={(e) => setQuery(e.target.value)} aria-label={b.search} placeholder={b.searchHint}
            className="rg-input h-[2.125rem] rounded-full bg-[#fbfaf8] pr-2.5 pl-9" />
        </label>
        <label className="flex flex-[0_1_13.75rem] items-center gap-2 text-[0.75rem] font-bold whitespace-nowrap text-accent-foreground">
          {b.status}
          <select suppressHydrationWarning value={state} onChange={(e) => setState(e.target.value)} aria-label={b.filter} className="rg-input h-[2.125rem] flex-1 rounded-full bg-[#fbfaf8]">
            <option value="">{fill(b.allStatuses, { n: matched.length })}</option>
            {states.map((name) => (
              <option key={name} value={name}>
                {b.state[name]} ({matched.filter((row) => row.state === name).length})
              </option>
            ))}
          </select>
        </label>
        <span aria-live="polite" className="ml-auto text-[0.75rem] whitespace-nowrap text-[#4a4844]">
          {fill(b.showing, { n: shown.length, total: rows.length })}
        </span>
      </div>
      <div className="overflow-x-auto">
        <div className="min-w-[43.75rem]">
          <div className="flex flex-wrap gap-3.5 border-b border-[#e4e2dd] px-4 py-2.5 text-[0.6875rem] text-muted-foreground">
            {(["met", "unclear", "notMet", "unchecked"] as const).map((mark) => (
              <span key={mark} className="inline-flex items-center gap-[0.3125rem]">
                <i className="h-2 w-2.5 rounded-[2px]" style={{ background: markColour[mark] }} aria-hidden />
                {b[mark]}
              </span>
            ))}
          </div>
          {shown.length === 0 && <p className="px-4 py-3.5 text-[0.8125rem] text-muted-foreground">{rows.length ? b.noMatch : b.none}</p>}
          <ul>
            {shown.map((row) => {
              const look = looks[lookOf[row.state]];
              const main = row.action === "continue" || row.action === "rerun";
              return (
                <li
                  key={row.id}
                  className="grid grid-cols-[2.75rem_minmax(10rem,1.4fr)_minmax(8.75rem,1fr)_minmax(8.75rem,1fr)_8.25rem] items-center gap-4 border-b border-[#e4e2dd] px-4 py-3.5"
                  style={{ boxShadow: `inset 3px 0 0 ${look.line}` }}
                >
                  <span aria-hidden className={cn("flex size-11 items-center justify-center rounded-[0.625rem] border text-[0.875rem] font-extrabold", look.tile)}>
                    {initialsOf(row.name)}
                  </span>
                  <div className="flex min-w-0 flex-col gap-[0.1875rem]">
                    <Link href={row.href} className="text-[0.875rem] font-bold hover:underline">
                      {row.name}
                    </Link>
                    <span className="text-[0.6875rem] text-muted-foreground">
                      {row.bidId ? <span className="font-mono">{row.bidId}</span> : b.noBidId} · {row.files.length === 1 ? b.file : fill(b.files, { n: row.files.length })}
                    </span>
                  </div>
                  <div className="flex flex-col gap-1.5">
                    <span className="text-[0.6875rem] font-bold tracking-[0.04em] text-[#4a4844] uppercase">{range ? fill(b.checklist, { range }) : b.checklistOnly}</span>
                    <div className="flex gap-[3px]" aria-hidden>
                      {(row.marks.length ? row.marks : (["unchecked"] as const)).map((mark, i) => (
                        <i key={i} className="h-2 flex-1 rounded-[2px]" style={{ background: markColour[mark] }} />
                      ))}
                    </div>
                    <span className="text-[0.6875rem] text-muted-foreground">{row.checked}</span>
                  </div>
                  <div className="flex flex-col gap-1.5">
                    <Steps step={row.step} names={names} />
                    <span className="text-[0.6875rem] text-muted-foreground">{row.stepText}</span>
                  </div>
                  <div className="flex flex-col items-end gap-2 justify-self-end">
                    <RoundTag colour={look.tag}>
                      {row.state === "qualified" ? "✓ " : row.state === "disqualified" ? "✕ " : ""}
                      {b.state[row.state]}
                    </RoundTag>
                    <Link href={row.href} className={cn(main ? "rg-btn border-0 font-bold" : "rg-btn2 bg-transparent", "h-8 text-[0.75rem]")}>
                      {b[row.action]}
                      {main && <span aria-hidden>›</span>}
                    </Link>
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
      </div>
    </>
  );
}
