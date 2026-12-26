import { CircleAlert, CircleCheck, CircleDot, ShieldCheck, TriangleAlert } from "lucide-react";

import type { Locale } from "@/i18n/config";
import type { AiLabel, AiNote, Level, ResultStage } from "@/features/pricing/server/price-evaluation";
import { fill, tr } from "@/lib/format";
import { cn } from "@/lib/utils";

import { Pill, type Tone } from "../status-badge";

const labelStyle: Record<AiLabel, [Tone, typeof CircleCheck]> = {
  strong: ["success", ShieldCheck],
  acceptable: ["info", CircleCheck],
  review: ["warning", TriangleAlert],
};

/** The AI's one-word view of a bidder: Strong / Acceptable / Needs a look. */
export function AiLabelPill({ label, text }: { label: AiLabel; text: string }) {
  const [tone, Icon] = labelStyle[label];
  return <Pill tone={tone} Icon={Icon} label={text} />;
}

const stageTone: Record<ResultStage, Tone> = { technical: "info", financial: "warning", awarded: "success" };

export function StagePill({ stage, text }: { stage: ResultStage; text: string }) {
  return <Pill tone={stageTone[stage]} label={text} />;
}

const levelStyle: Record<Level, { Icon: typeof CircleCheck; className: string }> = {
  good: { Icon: CircleCheck, className: "text-success" },
  ok: { Icon: CircleDot, className: "text-info" },
  warn: { Icon: CircleAlert, className: "text-warning" },
};

/** One AI observation: a coloured icon (and its word for screen readers), a title and the note. */
export function NoteRow({
  title,
  note,
  levelText,
  locale,
}: {
  title: string;
  note: AiNote;
  levelText: string;
  locale: Locale;
}) {
  const { Icon, className } = levelStyle[note.level];
  return (
    <div className="flex gap-3">
      <Icon className={cn("mt-0.5 size-5 shrink-0", className)} aria-hidden />
      <div className="min-w-0 space-y-0.5">
        <p className="text-sm font-semibold">
          {title} <span className={cn("text-xs font-bold uppercase", className)}>· {levelText}</span>
        </p>
        <p className="text-[14.5px] leading-relaxed text-muted-foreground">{tr(note.text, locale)}</p>
      </div>
    </div>
  );
}

/** Just the coloured icon and the level word, for the comparison table. */
export function LevelMark({ level, text }: { level: Level; text: string }) {
  const { Icon, className } = levelStyle[level];
  return (
    <span className={cn("inline-flex items-center gap-1.5 text-sm font-semibold", className)}>
      <Icon className="size-4" aria-hidden />
      {text}
    </span>
  );
}

/** "4.2% below" / "2.0% above" the estimate. */
export function vsEstimate(pct: number, words: { below: string; above: string }): string {
  return fill(pct <= 0 ? words.below : words.above, { pct: Math.abs(pct).toFixed(1) });
}
