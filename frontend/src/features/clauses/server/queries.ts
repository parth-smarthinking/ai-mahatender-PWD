import "server-only";

/*
  The clauses the DTP is built from, and the kinds of work each one is for (GET /clauses).
  Administrators only. A saved edit is live at once: the next tender generated uses it.
*/

import { apiFetch } from "@/lib/api";
import { getToken } from "@/lib/auth";
import { orUndefined, type HistoryEntry } from "@/lib/drafts-api";

export interface Clause {
  id: string;
  division: string;
  format: string;
  section: string;
  sort_order: number;
  title: string;
  text: string;
  locked: boolean; // standard legal text: no blanks, values never change it
  match_all: boolean; // printed only when ALL its labels are picked, not just one
  active: boolean;
  labels: string[]; // kinds of work; none = all works
  updated_at: string;
  updated_by?: string | null;
}

/** All clauses of a DTP format, in printing order. undefined: this backend has no clauses yet. */
export async function getClauses(division: string, format: string): Promise<Clause[] | undefined> {
  const query = new URLSearchParams({ division, format });
  return orUndefined(apiFetch<Clause[]>(`/clauses?${query}`, { token: await getToken() }));
}

export async function getClauseHistory(id: string): Promise<HistoryEntry[]> {
  return apiFetch<HistoryEntry[]>(`/clauses/${encodeURIComponent(id)}/history`, { token: await getToken() });
}
