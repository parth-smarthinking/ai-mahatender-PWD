import { redirect } from "next/navigation";

import { getLocale } from "@/i18n/dictionaries";

/**
 * The old drafting page with sample data, replaced by "Create tender with AI". Old links go
 * there.
 */
export default async function NitPage() {
  redirect(`/${await getLocale()}/officer/drafts`);
}
