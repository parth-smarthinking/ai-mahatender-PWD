import { NitAssistant } from "@/components/nit-assistant";
import { PageHeader } from "@/components/page-header";
import { exampleClauses, nitDefaults, workTypeLabels } from "@/dummy-data";
import type { WorkType } from "@/dummy-data/types";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { tr } from "@/lib/format";

export async function generateMetadata() {
  return { title: (await getDictionary()).nit.title };
}

export default async function NitPage() {
  const [dict, locale] = await Promise.all([getDictionary(), getLocale()]);
  return (
    <>
      <PageHeader title={dict.nit.title} description={dict.nit.subtitle} />
      <NitAssistant
        locale={locale}
        defaults={nitDefaults}
        workTypes={(Object.keys(workTypeLabels) as WorkType[]).map((value) => ({
          value,
          label: tr(workTypeLabels[value], locale),
        }))}
        clauses={exampleClauses.map((c) => ({ id: c.id, text: c.text, verdict: c.verdict, explanation: tr(c.explanation, locale) }))}
        labels={{
          ...dict.nit,
          estimatedCostLabel: dict.common.estimatedCost,
          completion: dict.common.completion,
          months: dict.common.months,
          workType: dict.common.workType,
          copied: dict.common.copied,
        }}
      />
    </>
  );
}
