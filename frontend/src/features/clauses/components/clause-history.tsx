import { when } from "@/components/drafts/draft-meta";
import { wordsOf } from "@/components/drafts/setup-names";
import type { HistoryEntry } from "@/lib/drafts-api";
import { fill } from "@/lib/format";

export interface HistoryLabels {
  empty: string;
  by: string;
  system: string;
  before: string;
  after: string;
  none: string;
  yes: string;
  no: string;
  actions: Record<string, string>;
  fields: Record<string, string>;
}

/** Who changed the clause, when, and each value before and after. Newest first, like a draft's history. */
export function ClauseHistory({ entries, works, labels }: { entries: HistoryEntry[]; works: Record<string, string>; labels: HistoryLabels }) {
  if (entries.length === 0) return <p className="text-[0.8125rem] text-muted-foreground">{labels.empty}</p>;
  const shown = (v: unknown): string => {
    if (v === null || v === undefined || v === "") return labels.none;
    if (typeof v === "boolean") return v ? labels.yes : labels.no;
    if (Array.isArray(v)) return v.length ? v.map((x) => works[String(x)] ?? String(x)).join(", ") : labels.none;
    return typeof v === "object" ? JSON.stringify(v) : String(v);
  };
  return (
    <ol className="dr-timeline">
      {[...entries].sort((a, b) => b.at.localeCompare(a.at)).map((e, i) => (
        <li key={i} className="dr-event" data-kind="changed">
          <span className="dr-dot" aria-hidden />
          <div className="pk-card dr-eventCard">
            <b>{labels.actions[e.action] ?? e.action}</b>
            <span>
              {when(e.at)} · {fill(labels.by, { who: e.by_name ?? e.by ?? labels.system })}
            </span>
            <div className="flex flex-col gap-3">
              {Object.keys({ ...e.before, ...e.after })
                .filter((name) => JSON.stringify(e.before?.[name]) !== JSON.stringify(e.after?.[name]))
                .map((name) => (
                  <div key={name} className="cl-change">
                    <b>{labels.fields[name] ?? wordsOf(name)}</b>
                    {e.before && (
                      <del>
                        <span className="sr-only">{labels.before}: </span>
                        {shown(e.before[name])}
                      </del>
                    )}
                    <ins>
                      <span className="sr-only">{labels.after}: </span>
                      {shown(e.after?.[name])}
                    </ins>
                  </div>
                ))}
            </div>
          </div>
        </li>
      ))}
    </ol>
  );
}
