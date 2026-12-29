import "server-only";

import { notFound, redirect } from "next/navigation";

import type { Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { getCurrentUser } from "@/lib/auth";
import {
  CALCULATED_NAMES,
  getDraft,
  getSetupOptions,
  listDraftTemplates,
  type Draft,
  type DraftTemplate,
  type TemplateField,
  type TemplateStep,
} from "@/lib/drafts-api";
import { isUuid } from "@/lib/tenders-api";

import { setupNames, wordsOf } from "./setup-names";

/**
 * The draft of a page and its form. An older draft has the form of its template. A draft with a
 * setup brings its own steps; it also has `names` (the setup in words) and `options`.
 * An evaluator goes to the list, which says who may do this.
 */
export async function loadDraft(id: string, locale: Locale) {
  if (!isUuid(id)) notFound();
  const user = await getCurrentUser();
  if (user?.role === "evaluator") redirect(`/${locale}/officer/drafts`);
  const [draft, templates] = await Promise.all([getDraft(id), listDraftTemplates()]);
  if (!draft) notFound();
  const template = templates.find((t) => t.key === draft.template_key);
  if (!draft.setup) return { draft, template };
  const [options, dict] = await Promise.all([getSetupOptions(), getDictionary()]);
  return { draft, template: ownForm(draft, templates, dict.drafts), options, names: setupNames(draft.setup, options) };
}

/** The step with the calculated values has the key "money". (An older template's "money" step is an ordinary one.) */
export const isMoneyStep = (draft: Draft, step: TemplateStep | undefined) => !!draft.setup && step?.key === "money";

/**
 * The form of a draft with a setup, in the shape of a template. The steps give the names of
 * their fields; what a name means comes from `form_fields`. The agreed contract leaves that out,
 * so until the backend sends it, a name the division templates share (notice number, name of
 * work, items ...) is taken from them, and any other is a plain text box.
 */
function ownForm(draft: Draft, templates: DraftTemplate[], d: Awaited<ReturnType<typeof getDictionary>>["drafts"]): DraftTemplate {
  const known = [draft.form_fields ?? [], ...templates.map((t) => t.fields)].flat();
  const calculated: readonly string[] = CALCULATED_NAMES;
  const names: Record<string, string> = d.money.names;
  const plain = (name: string): TemplateField => ({
    name,
    label: wordsOf(name),
    type: name === "items" || name === "requirements" ? name : "text",
    required: false,
    default: null,
    example: null,
    help: null,
    max_length: null,
    pattern: null,
  });
  // The errors of the calculated values belong to the money step, though it lists no fields
  const steps = (draft.steps ?? []).map((st) => (isMoneyStep(draft, st) ? { ...st, fields: [...new Set([...st.fields, ...calculated])] } : st));
  const fields = steps.flatMap((st) =>
    st.fields.map((name) =>
      isMoneyStep(draft, st) && calculated.includes(name) ? { ...plain(name), label: names[name] } : (known.find((f) => f.name === name) ?? plain(name)),
    ),
  );
  return { key: draft.template_key, title: draft.template_title, division: draft.setup!.division, version: 1, documents: d.doc, fields, steps };
}
