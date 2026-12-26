import Link from "next/link";

import { IconTile, Panel } from "@/components/paper";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries";
import type { PipelineStage, Stage } from "@/lib/dashboard-api";
import { fill } from "@/lib/format";

const colours: Record<Stage | "signed", { dot: string; count: string }> = {
  drafting: { dot: "#9a7425", count: "#7a5a16" },
  bids_open: { dot: "#36557f", count: "#1f3a5f" },
  technical: { dot: "#2c6e68", count: "#1f4f4b" },
  prices: { dot: "#5b4bc4", count: "#4a3ba8" },
  awarded: { dot: "#1e7b45", count: "#155c33" },
  signed: { dot: "#8a877f", count: "#4a4844" },
};

/** The last two steps happen on paper: nobody can record them in the system yet. */
const RECORDED = new Set<string>(["drafting", "bids_open", "technical", "prices"]);

export function Pipeline({ stages, dict, locale }: { stages: PipelineStage[]; dict: Dictionary; locale: Locale }) {
  const p = dict.officer.pipeline;
  const base = `/${locale}/officer`;
  const href = (stage: Stage, id: string) =>
    ({ drafting: `${base}/drafts/${id}`, prices: `${base}/evaluations/${id}` } as Partial<Record<Stage, string>>)[stage] ?? `${base}/tenders/${id}`;
  const reference = (stage: Stage, value: string | null) => (stage !== "drafting" ? value : value ? fill(p.notice, { n: value }) : p.noNumber);
  const columns = [...stages, { stage: "signed" as const, total: 0, newest: [] }];
  return (
    <Panel id="pipeline" title={p.title} icon={<IconTile icon="papers" colour="navy" />} end={<span className="pk-hint">{p.hint}</span>}>
      <div className="oh-pipe">
        {columns.map(({ stage, total, newest }) => (
          <div key={stage} className="oh-stage" data-now={stage === "technical"}>
            <h3>
              <i style={{ background: colours[stage].dot }} aria-hidden />
              {p.stages[stage]}
            </h3>
            <span className="oh-count figures" style={{ color: colours[stage].count }}>
              {total === 0 && !RECORDED.has(stage) ? "–" : total}
            </span>
            {stage !== "signed" &&
              newest.map((item) => (
                <Link key={item.id} href={href(stage, item.id)}>
                  <b className="uppercase">{reference(stage, item.reference)}</b>
                  <span className="line-clamp-2">{item.title ?? p.noName}</span>
                </Link>
              ))}
            {total === 0 && <span className="text-xs text-[#73706a]">{RECORDED.has(stage) ? p.none : p.notRecorded}</span>}
          </div>
        ))}
      </div>
    </Panel>
  );
}
