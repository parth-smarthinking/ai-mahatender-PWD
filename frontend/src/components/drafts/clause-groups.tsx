import type { ClausePreview } from "@/lib/drafts-api";

import { wordsOf } from "./setup-names";

/**
 * The clauses that will be printed, by section, each with the kinds of work it is for. On the
 * review of a tender, and where an administrator tries a combination of works.
 */
export function ClauseGroups({
  clauses,
  works,
  sections,
  allWorks,
}: {
  clauses: ClausePreview[];
  works: Record<string, string>; // names of the kinds of work
  sections: Record<string, string>; // names of the sections; another one shows its key in words
  allWorks: string;
}) {
  const groups = new Map<string, ClausePreview[]>();
  for (const c of clauses) groups.set(c.section, [...(groups.get(c.section) ?? []), c]);
  return (
    <div className="flex flex-col gap-3">
      {[...groups].map(([section, list]) => (
        <section key={section} aria-label={sections[section] ?? wordsOf(section)}>
          <h4 className="dr-eyebrow">
            {sections[section] ?? wordsOf(section)} · {list.length}
          </h4>
          <ul className="dr-clauses">
            {list.map((c, i) => (
              <li key={i}>
                <span className="min-w-0 flex-1 break-words">{c.title}</span>
                {c.labels.length === 0 ? (
                  <span className="pk-chip pk-grey">{allWorks}</span>
                ) : (
                  c.labels.map((l) => (
                    <span key={l} className="pk-chip pk-teal">{works[l] ?? wordsOf(l)}</span>
                  ))
                )}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
