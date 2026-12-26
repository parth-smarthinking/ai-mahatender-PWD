import "server-only";

import { notFound, redirect } from "next/navigation";

import type { Locale } from "@/i18n/config";
import { getCurrentUser } from "@/lib/auth";
import { getDraft, listDraftTemplates } from "@/lib/drafts-api";
import { isUuid } from "@/lib/tenders-api";

/** The draft of a page and its template. An evaluator goes to the list, which says who may do this. */
export async function loadDraft(id: string, locale: Locale) {
  if (!isUuid(id)) notFound();
  const user = await getCurrentUser();
  if (user?.role === "evaluator") redirect(`/${locale}/officer/drafts`);
  const [draft, templates] = await Promise.all([getDraft(id), listDraftTemplates()]);
  if (!draft) notFound();
  return { draft, template: templates.find((t) => t.key === draft.template_key) };
}
