import { CheckCheck, Info, ListChecks, Play, RefreshCw, TriangleAlert } from "lucide-react";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";

import { ActionButton } from "@/components/action-button";
import { LiveMatrix } from "@/components/evaluation/live-matrix";
import { OverallBadge, ResultBadge } from "@/components/status-badge";
import { TenderHeader } from "@/components/tender-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getCurrentUser } from "@/lib/auth";
import { getTender } from "@/lib/data";
import { runEvaluation } from "@/lib/evaluation-actions";
import { CRITERIA_EDITABLE, getChecklist, getTenderEvaluation, listCriteria, type Overall } from "@/lib/evaluation-api";
import { fill } from "@/lib/format";

export async function generateMetadata() {
  return { title: (await getDictionary()).evaluation.title };
}

/** The evaluation matrix, live from the backend (step 7): bids × criteria. */
export default async function EvaluationPage({ params }: PageProps<"/[lang]/officer/tenders/[id]/evaluation">) {
  const { id } = await params;
  const [dict, locale, tender, user] = await Promise.all([getDictionary(), getLocale(), getTender(id), getCurrentUser()]);
  if (!tender) notFound();
  const base = `/${locale}/officer/tenders/${id}`;
  if (await getChecklist(id)) redirect(base);
  const [evaluation, criteria] = await Promise.all([getTenderEvaluation(id), listCriteria(id)]);
  if (criteria.some((c) => c.clause || ["required_documents", "tender_fee", "earnest_money", "verified_experience"].includes(c.check ?? ""))) {
    redirect(`${base}/criteria`);
  }

  const e = dict.liveEval;
  const isOfficer = user?.role === "admin" || user?.role === "tender_officer";
  const notStarted = CRITERIA_EDITABLE.includes(tender.status);
  const running = tender.status === "under_evaluation";
  const fields = { locale, tender_id: id };
  const titles = Object.fromEntries(criteria.map((c) => [c.code, c.title]));

  const cells = evaluation.bids.flatMap((b) => b.results);
  const decided = cells.filter((r) => r.officer_status !== null).length;
  const changed = cells.filter((r) => r.system_changed_since_decision).length;
  const overallCount = (s: Overall) => evaluation.bids.filter((b) => b.suggested === s).length;

  return (
    <>
      <TenderHeader
        tender={tender}
        locale={locale}
        active="evaluation"
        labels={{ back: dict.nav.tenders, status: dict.tenderStatus[tender.status], tabs: dict.tabs }}
        description={notStarted ? e.notStartedSubtitle : e.subtitle}
        actions={
          isOfficer &&
          running && (
            <ActionButton
              action={runEvaluation}
              fields={{ ...fields, mode: "rerun" }}
              label={e.rerun}
              icon={<RefreshCw className="size-5" aria-hidden />}
              variant="outline"
              errors={dict.actionErrors}
            />
          )
        }
      />

      {notStarted ? (
        <Card className="items-center py-12 text-center">
          <CardContent className="flex max-w-lg flex-col items-center gap-4">
            <span className="grid size-14 place-items-center rounded-2xl bg-secondary text-primary">
              <Play className="size-7" aria-hidden />
            </span>
            <p className="text-lg font-semibold">{e.notStarted}</p>
            {criteria.length === 0 ? (
              <>
                <p className="text-muted-foreground">{e.needCriteria}</p>
                <Button asChild size="lg" variant="outline">
                  <Link href={`${base}/criteria`}>
                    <ListChecks className="size-5" aria-hidden />
                    {dict.tabs.criteria}
                  </Link>
                </Button>
              </>
            ) : evaluation.bids.length === 0 ? (
              <p className="text-muted-foreground">{e.needBids}</p>
            ) : isOfficer ? (
              <>
                <p className="text-muted-foreground">{fill(e.startHint, { n: evaluation.bids.length })}</p>
                <ActionButton
                  action={runEvaluation}
                  fields={{ ...fields, mode: "start" }}
                  label={e.start}
                  icon={<Play className="size-5" aria-hidden />}
                  confirm={e.startConfirm}
                  errors={dict.actionErrors}
                />
              </>
            ) : (
              <p className="text-muted-foreground">{e.evaluatorWait}</p>
            )}
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-5">
          {tender.status === "evaluated" && (
            <p className="flex items-start gap-3 rounded-2xl bg-success-soft p-4 text-[15px] text-success">
              <CheckCheck className="mt-0.5 size-5 shrink-0" aria-hidden />
              {e.finished}
            </p>
          )}
          {!running && tender.status !== "evaluated" && (
            <p className="flex items-start gap-3 rounded-2xl bg-muted p-4 text-[15px] text-muted-foreground">
              <Info className="mt-0.5 size-5 shrink-0" aria-hidden />
              {e.lockedNote}
            </p>
          )}

          {/* Where the review stands */}
          <div className="flex flex-col gap-4 rounded-2xl border bg-card p-5 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex-1 space-y-2">
              <p className="font-semibold">{fill(e.decidedOf, { done: decided, total: cells.length })}</p>
              <div className="h-2 max-w-md overflow-hidden rounded-full bg-muted">
                <div
                  className="h-full bg-primary transition-all"
                  style={{ width: `${cells.length ? (decided / cells.length) * 100 : 0}%` }}
                />
              </div>
              {changed > 0 && (
                <p className="flex items-center gap-2 text-sm text-warning">
                  <TriangleAlert className="size-4" aria-hidden />
                  {e.legendChanged}: {changed}
                </p>
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              {(["QUALIFIED", "CLARIFICATION_NEEDED", "DISQUALIFIED"] as const).map((s) => (
                <OverallBadge key={s} status={s} label={`${overallCount(s)} ${dict.overall[s]}`} />
              ))}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-sm text-muted-foreground">
            <span className="flex items-center gap-2">
              <Info className="size-4" aria-hidden />
              {e.howTo}
            </span>
            <span className="flex flex-wrap gap-2">
              {(["MET", "NOT_MET", "UNCLEAR"] as const).map((s) => (
                <ResultBadge key={s} status={s} label={dict.criterionStatus[s.toLowerCase() as "met" | "not_met" | "unclear"]} />
              ))}
            </span>
            <span className="flex items-center gap-1.5">
              <span className="grid size-4 place-items-center rounded-full bg-foreground/75 text-[9px] font-bold text-white">✓</span>
              {e.legendDecided}
            </span>
          </div>

          <LiveMatrix
            bids={evaluation.bids}
            codes={evaluation.criteria}
            titles={titles}
            bidHref={(bidId) => `${base}/bids/${bidId}`}
            labels={{
              bidder: dict.common.bidder,
              result: dict.evaluation.result,
              decidedOf: e.decidedOf,
              legendChanged: e.legendChanged,
              status: {
                NOT_APPLICABLE: dict.verification.notApplicable,
                MET: dict.criterionStatus.met,
                NOT_MET: dict.criterionStatus.not_met,
                UNCLEAR: dict.criterionStatus.unclear,
              },
              overall: dict.overall,
              bidStatus: dict.bidStatus,
            }}
          />
        </div>
      )}
    </>
  );
}
