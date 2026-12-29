import Link from "next/link";

import { DraftIcon } from "@/components/drafts/icons";
import { wordsOf } from "@/components/drafts/setup-names";

import type { Clause } from "../server/queries";

/** The clauses in printing order. The title opens the clause beside the list. */
export function ClauseList({
  clauses,
  open,
  href,
  works,
  sections,
  labels,
}: {
  clauses: Clause[];
  open: string | undefined; // the clause that is open
  href: (id: string) => string;
  works: Record<string, string>;
  sections: Record<string, string>;
  labels: { title: string; order: string; section: string; clauseTitle: string; labels: string; locked: string; active: string; on: string; off: string; allWorks: string; empty: string };
}) {
  return (
    <div className="pk-card">
      <div className="overflow-x-auto" tabIndex={0} role="region" aria-label={labels.title}>
        <table className="pk-table min-w-[42rem]">
          <thead>
            <tr>
              <th scope="col" className="w-[8%]">{labels.order}</th>
              <th scope="col" className="w-[20%]">{labels.section}</th>
              <th scope="col" className="min-w-[9rem]">{labels.clauseTitle}</th>
              <th scope="col" className="w-[24%]">{labels.labels}</th>
              <th scope="col" className="w-[8%]">{labels.locked}</th>
              <th scope="col" className="w-[8%]">{labels.active}</th>
            </tr>
          </thead>
          <tbody>
            {clauses.length === 0 && (
              <tr>
                <td colSpan={6} className="text-muted-foreground">{labels.empty}</td>
              </tr>
            )}
            {clauses.map((c) => (
              <tr key={c.id} className="cl-row" data-open={c.id === open} data-off={!c.active}>
                <td className="font-mono">{c.sort_order}</td>
                <td>{sections[c.section] ?? wordsOf(c.section)}</td>
                <td>
                  <Link href={href(c.id)} scroll={false} aria-current={c.id === open ? "true" : undefined} className="cl-open">
                    {c.title}
                  </Link>
                </td>
                <td>
                  <span className="flex flex-wrap gap-1.5">
                    {c.labels.length === 0 && <span className="pk-chip pk-grey">{labels.allWorks}</span>}
                    {c.labels.map((l) => (
                      <span key={l} className="pk-chip pk-teal">{works[l] ?? wordsOf(l)}</span>
                    ))}
                  </span>
                </td>
                <td>
                  {c.locked && (
                    <span role="img" aria-label={labels.locked} title={labels.locked}>
                      <DraftIcon name="lock" />
                    </span>
                  )}
                </td>
                <td className={c.active ? "font-semibold text-success" : "font-semibold text-muted-foreground"}>{c.active ? labels.on : labels.off}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
