import { NewTenderForm } from "@/components/new-tender-form";
import { PageHeader } from "@/components/page-header";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { requireUser } from "@/lib/auth";

export async function generateMetadata() {
  return { title: (await getDictionary()).newTender.title };
}

export default async function NewTenderPage() {
  const [dict, locale] = await Promise.all([getDictionary(), getLocale()]);
  await requireUser(["admin", "tender_officer"], locale); // evaluators are read-only
  const n = dict.newTender;

  return (
    <>
      <PageHeader back={{ href: `/${locale}/officer/tenders`, label: dict.nav.tenders }} title={n.title} description={n.subtitle} />
      <NewTenderForm locale={locale} labels={n} regionNames={dict.regions} />
    </>
  );
}
