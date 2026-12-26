import "server-only";

/*
  The figures of the Reports page for one financial year (GET /dashboard/reports), counted by
  the backend's database. A financial year is named by its first year: 2026 = 2026-27.
*/

import { apiFetch } from "@/lib/api";
import { getToken } from "@/lib/auth";
import type { PriceStage } from "@/features/pricing/server/queries";

export interface ReportTender {
  id: string;
  reference_no: string;
  title: string;
  stage: PriceStage;
  bids: { total: number; qualified: number; clarification: number; disqualified: number; pending: number };
  final: boolean; // every bid has a final result that stands
  prices: { company: string; label: string; total: string; percent: string | null; unusually_low: boolean }[]; // lowest first
  boq_items: number;
  low_percent: string | null;
}

export interface ReportFigures {
  year: number;
  years: number[];
  tenders: number;
  with_results: number;
  bidders_checked: number;
  documents_read: number;
  qualified: number;
  below_estimate: string | null; // null: no bids are ranked
  percent: string | null; // L1 against the estimate, over the ranked tenders
  reasons: { title: string; bidders: number }[];
  items: ReportTender[];
}

export async function getReportFigures(year: number | null): Promise<ReportFigures> {
  return apiFetch<ReportFigures>(`/dashboard/reports${year ? `?year=${year}` : ""}`, { token: await getToken() });
}
