import type { Dictionary } from "@/i18n/dictionaries";
import type { FieldSource } from "@/lib/drafts-api";

import { DocumentStack } from "./document-stack";
import type { stackFor } from "./draft-meta";
import { SourceBadge } from "./source-badge";

const sources: FieldSource[] = ["officer", "template", "ai"];

/** Beside the form: the papers with the values so far, how many steps are filled, and what the source marks mean. */
export function ProgressPanel({ stack, d }: { stack: ReturnType<typeof stackFor>; d: Dictionary["drafts"] }) {
  const meaning: Partial<Record<FieldSource, string>> = { officer: d.sourceHint.officer, template: d.sourceHint.template, ai: d.sourceAi };
  return (
    <aside className="flex flex-col gap-4">
      <section className="pk-card dr-progress">
        <DocumentStack sheets={stack.sheets} state={stack.state} stamp={stack.stamp} summary={stack.summary} />
        <dl>
          <div>
            <dt>{d.steps.filled}</dt>
            <dd>
              {stack.done}
              <span>/{stack.total}</span>
            </dd>
          </div>
          <div className="dr-papers">
            {stack.documents.map((title) => (
              <div key={title}>{title}</div>
            ))}
          </div>
        </dl>
      </section>
      <section aria-labelledby="sources" className="pk-card flex flex-col gap-2.5 px-[1.125rem] py-4">
        <h2 id="sources" className="text-[0.8125rem] font-bold tracking-normal">
          {d.sources}
        </h2>
        <ul className="flex flex-col gap-2 text-[0.78125rem] text-[#4a4844]">
          {sources.map((source) => (
            <li key={source} className="flex items-center gap-2.5">
              <SourceBadge source={source} label={d.source[source]} /> {meaning[source]}
            </li>
          ))}
        </ul>
      </section>
    </aside>
  );
}
