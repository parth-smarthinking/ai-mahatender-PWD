import "server-only";

import { CALCULATED_NAMES, type Draft } from "@/lib/drafts-api";

import { textOf } from "./draft-meta";
import type { MoneyRow } from "./money-step";

/** The calculated values as rows. `check`: also say what is missing, once the officer tried to go on. */
export function moneyRows(draft: Draft, names: Record<string, string>, check: boolean): MoneyRow[] {
  return CALCULATED_NAMES.map((name) => {
    const c = draft.calculated?.[name];
    const value = c?.value ?? textOf(draft, name);
    return {
      name,
      label: names[name],
      value,
      rule: c?.rule ?? "",
      overridden: c?.overridden ?? false,
      error: (check || value !== "") && draft.errors[name] ? draft.errors[name] : null,
      warnings: draft.warnings.filter((w) => w.field === name).map((w) => w.message),
    };
  });
}
