import type { Dictionary } from "@/i18n/dictionaries";
import type { WordChange } from "@/lib/drafts-api";
import { fill } from "@/lib/format";

import { DraftIcon } from "./icons";
import { wordsOf } from "./setup-names";

/** What the officer changed in the Word files, paragraph by paragraph, for whoever approves. */
export function WordChanges({ changes, d }: { changes: WordChange[]; d: Dictionary["drafts"] }) {
  const w = d.word;
  const names: Record<string, string> = w.values;
  return (
    <section aria-labelledby="word-changes">
      <h2 id="word-changes" className="text-[0.9375rem] font-bold tracking-normal">
        {fill(w.changesTitle, { n: changes.length })}
      </h2>
      <p className="mt-0.5 text-[0.78125rem] text-muted-foreground">{w.changesHint}</p>
      <ul className="mt-1.5 max-h-96 overflow-auto" tabIndex={0} aria-labelledby="word-changes">
        {changes.map((c, i) => (
          <li key={i} className="dr-check">
            <span className={c.locked || c.values.length ? "text-[#7a4d00]" : "text-muted-foreground"}>
              <DraftIcon name={c.locked || c.values.length ? "warning" : "pencil"} size={1.125} />
            </span>
            <span className="min-w-0 break-words">
              <b>{d.doc[c.document]}</b>
              {c.locked && <span className="block font-semibold text-[#7a4d00]">{w.locked}</span>}
              {c.values.length > 0 && <span className="block font-semibold text-[#7a4d00]">{fill(w.valueGone, { names: c.values.map((v) => names[v] ?? wordsOf(v)).join(", ") })}</span>}
              {c.before && (
                <span className="block text-danger">
                  <span className="font-semibold">{c.after ? w.before : w.removed}:</span> <s>{c.before}</s>
                </span>
              )}
              {c.after && (
                <span className="block text-[#1e7b45]">
                  <span className="font-semibold">{c.before ? w.after : w.added}:</span> {c.after}
                </span>
              )}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
