import type { CalculatedName, Draft, DraftSetup, SetupOptions } from "@/lib/drafts-api";
import { formatINR } from "@/lib/format";

/** "bid_capacity" -> "Bid capacity", "ei" -> "EI": for a key that has no name of its own. */
export function wordsOf(key: string): string {
  const words = key.replaceAll("_", " ").trim();
  return words.length <= 3 ? words.toUpperCase() : words.charAt(0).toUpperCase() + words.slice(1);
}

/** A calculated value: "15719" -> "₹15,719"; "36 Months" stays as it is. */
export function moneyText(name: CalculatedName, value: string): string {
  return name !== "time_limit" && !name.startsWith("defect_liability") && /^\d+(\.\d+)?$/.test(value) ? formatINR(Number(value)) : value;
}

export interface WorkName {
  key: string;
  title: string;
}

export interface SetupNames {
  division: string;
  office: string;
  works: WorkName[]; // in the order they were picked
}

/** The kinds of work that have items of their own (a maintenance contract has none). */
export const subWorkNames = (draft: Pick<Draft, "sub_works">): WorkName[] => (draft.sub_works ?? []).map((w) => ({ key: w.work_type, title: w.title }));

/** A draft's setup in words. */
export function setupNames(setup: DraftSetup, options: SetupOptions[] | undefined): SetupNames {
  const division = options?.find((o) => o.division === setup.division);
  return {
    division: division?.title ?? wordsOf(setup.division),
    office: division?.offices.find((o) => o.key === setup.office)?.name ?? wordsOf(setup.office),
    works: setup.work_types.map((key) => ({ key, title: division?.work_types.find((w) => w.key === key)?.title ?? wordsOf(key) })),
  };
}
