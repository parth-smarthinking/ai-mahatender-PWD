import {
  CircleAlert,
  CircleCheck,
  CircleDashed,
  CircleDot,
  CircleMinus,
  CircleX,
  FileCheck2,
  FileWarning,
  Lock,
  ScanLine,
  Trophy,
  type LucideIcon,
} from "lucide-react";

import type { BidStatus, BidDocument, CriterionStatus, TenderStatus } from "@/dummy-data/types";
import type { ApiTenderStatus } from "@/lib/tenders-api";
import { cn } from "@/lib/utils";

// Colour + icon + word together: the status is clear even without colour vision.
export type Tone = "success" | "danger" | "warning" | "info" | "neutral";

const toneClass: Record<Tone, string> = {
  success: "border-success/25 bg-success-soft text-success",
  danger: "border-danger/25 bg-danger-soft text-danger",
  warning: "border-warning/25 bg-warning-soft text-warning",
  info: "border-info/20 bg-info-soft text-info",
  neutral: "border-muted-foreground/20 bg-muted text-muted-foreground",
};

/**
 * A status as a soft pill in the status colour: the icon and the word, in small capitals. (Uppercase only changes Latin letters; Marathi reads as written.)
 */
export function Pill({
  tone,
  Icon,
  label,
  className,
}: {
  tone: Tone;
  Icon?: LucideIcon;
  label: string;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11.5px] leading-5 font-bold tracking-[0.05em] whitespace-nowrap uppercase shadow-[inset_0_1px_1px_rgb(255_255_255/70%)]",
        toneClass[tone],
        className,
      )}
    >
      {Icon && <Icon className="size-3.5" aria-hidden />}
      {label}
    </span>
  );
}

const bidStyle: Record<BidStatus | "pending", [Tone, LucideIcon]> = {
  qualified: ["success", CircleCheck],
  disqualified: ["danger", CircleX],
  clarification: ["warning", CircleAlert],
  pending: ["neutral", CircleDashed], // not checked yet
};

export function StatusBadge({ status, label }: { status: BidStatus | "pending"; label: string }) {
  const [tone, Icon] = bidStyle[status];
  return <Pill tone={tone} Icon={Icon} label={label} />;
}

export const criterionStyle: Record<CriterionStatus, [Tone, LucideIcon]> = {
  met: ["success", CircleCheck],
  not_met: ["danger", CircleX],
  unclear: ["warning", CircleAlert],
};

export function CriterionBadge({ status, label }: { status: CriterionStatus; label: string }) {
  const [tone, Icon] = criterionStyle[status];
  return <Pill tone={tone} Icon={Icon} label={label} />;
}

// Covers the sample statuses (bidder pages) and the backend's 7 statuses (officer pages).
const tenderStyle: Record<TenderStatus | ApiTenderStatus, [Tone, LucideIcon]> = {
  draft: ["neutral", CircleDashed],
  open: ["info", CircleDot],
  published: ["info", CircleDot],
  bid_closed: ["neutral", Lock],
  evaluation: ["warning", FileCheck2],
  under_evaluation: ["warning", FileCheck2],
  evaluated: ["success", CircleCheck],
  awarded: ["success", Trophy],
  cancelled: ["danger", CircleX],
};

export function TenderStatusBadge({ status, label }: { status: TenderStatus | ApiTenderStatus; label: string }) {
  const [tone, Icon] = tenderStyle[status];
  return <Pill tone={tone} Icon={Icon} label={label} />;
}

const qualityStyle: Record<BidDocument["quality"], [Tone, LucideIcon]> = {
  clear: ["success", CircleCheck],
  scanned: ["info", ScanLine],
  blurry: ["danger", CircleAlert],
};

export function QualityBadge({ quality, label }: { quality: BidDocument["quality"]; label: string }) {
  const [tone, Icon] = qualityStyle[quality];
  return <Pill tone={tone} Icon={Icon} label={label} />;
}

// ---------------------------------------------------------------- live evaluation (backend step 7)

type ResultStatus = "MET" | "NOT_MET" | "UNCLEAR" | "NOT_APPLICABLE";
const resultStyle: Record<ResultStatus, [Tone, LucideIcon]> = {
  MET: ["success", CircleCheck],
  NOT_MET: ["danger", CircleX],
  UNCLEAR: ["warning", CircleAlert],
  NOT_APPLICABLE: ["info", CircleMinus],
};
export const resultTone = (status: ResultStatus) => resultStyle[status];

export function ResultBadge({ status, label }: { status: ResultStatus; label: string }) {
  const [tone, Icon] = resultStyle[status];
  return <Pill tone={tone} Icon={Icon} label={label} />;
}

type Overall = "QUALIFIED" | "DISQUALIFIED" | "CLARIFICATION_NEEDED" | "NOT_EVALUATED";
const overallStyle: Record<Overall, [Tone, LucideIcon]> = {
  QUALIFIED: ["success", CircleCheck],
  DISQUALIFIED: ["danger", CircleX],
  CLARIFICATION_NEEDED: ["warning", CircleAlert],
  NOT_EVALUATED: ["neutral", CircleDashed],
};

export function OverallBadge({ status, label }: { status: Overall; label: string }) {
  const [tone, Icon] = overallStyle[status];
  return <Pill tone={tone} Icon={Icon} label={label} />;
}

const bidStateStyle: Record<string, [Tone, LucideIcon]> = {
  submitted: ["neutral", CircleDot],
  under_evaluation: ["info", FileCheck2],
  qualified: ["success", CircleCheck],
  disqualified: ["danger", CircleX],
  clarification_requested: ["warning", CircleAlert],
  shortfall: ["warning", FileWarning],
  withdrawn: ["neutral", CircleDashed],
};

/** The bid's own status in the backend (final once the officer finalizes). */
export function BidStateBadge({ status, label }: { status: string; label: string }) {
  const [tone, Icon] = bidStateStyle[status] ?? bidStateStyle.submitted;
  return <Pill tone={tone} Icon={Icon} label={label} />;
}
