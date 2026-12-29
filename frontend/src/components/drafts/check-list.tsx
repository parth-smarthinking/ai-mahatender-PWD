import type { VersionCheck } from "@/lib/drafts-api";
import { fill } from "@/lib/format";

import { DraftIcon } from "./icons";
import { wordsOf } from "./setup-names";

export interface CheckLabels {
  checkNames: Record<string, string>;
  checkHints: Record<string, string>;
  checkDoc: Record<string, string>;
  checkOk: string;
  checkFailed: string;
  checkWarning: string;
  checkPlace: string; // "Page {page}, line {line}"
  checkPage: string; // "Page {page}"
}

/** Something to look at that does not stop the officer. The backend counts it as passed, and says what in the detail. */
const isWarning = (c: VersionCheck) => c.level === "warning" && (!c.ok || !!c.detail);
const order = (c: VersionCheck) => (isWarning(c) ? 1 : c.ok ? 2 : 0);

/** The automatic checks of the documents: what stops them first (red), then warnings (amber), then what is fine. */
export function CheckList({ checks, labels }: { checks: VersionCheck[]; labels: CheckLabels }) {
  return (
    <ul className="mt-1.5">
      {[...checks].sort((a, b) => order(a) - order(b)).map((c, i) => {
        const warning = isWarning(c);
        const colour = c.ok && !warning ? "text-[#1e7b45]" : warning ? "text-[#7a4d00]" : "text-danger";
        const place = c.page != null && (c.line != null ? fill(labels.checkPlace, { page: c.page, line: c.line }) : fill(labels.checkPage, { page: c.page }));
        return (
          <li key={i} className="dr-check">
            <span role="img" aria-label={warning ? labels.checkWarning : c.ok ? labels.checkOk : labels.checkFailed} className={colour}>
              <DraftIcon name={warning ? "warning" : c.ok ? "ok" : "failed"} size={1.125} />
            </span>
            <span className="min-w-0 break-words">
              {labels.checkNames[c.check] ?? wordsOf(c.check)}
              {c.document && (
                <>
                  {" · "}
                  <span className="text-muted-foreground">{labels.checkDoc[c.document] ?? c.document}</span>
                </>
              )}
              {labels.checkHints[c.check] && <span className="block text-[0.75rem] text-muted-foreground">{labels.checkHints[c.check]}</span>}
              {(place || c.detail) && !(warning && labels.checkHints[c.check]) && ( // the hint of a warning says the same
                <span className={`block ${c.ok && !warning ? "text-danger" : colour}`}>
                  {place && <b>{place}</b>}
                  {place && c.detail && ": "}
                  {c.detail}
                </span>
              )}
            </span>
          </li>
        );
      })}
    </ul>
  );
}
