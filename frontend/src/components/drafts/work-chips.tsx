import type { WorkName } from "./setup-names";

/** The kinds of work of a tender, as small chips. */
export function WorkChips({ works }: { works: WorkName[] }) {
  return works.map((w) => (
    <span key={w.key} className="pk-chip pk-teal">
      {w.title}
    </span>
  ));
}
