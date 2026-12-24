import { PageHeader } from "@/components/page-header";
import { UploadTenderForm } from "@/components/upload-tender-form";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { requireUser } from "@/lib/auth";

export async function generateMetadata() {
  return { title: (await getDictionary()).uploadTender.title };
}

/** Upload tender: a tender made from its own papers (DTP, notice, BOQ). */
export default async function UploadTenderPage() {
  const [dict, locale] = await Promise.all([getDictionary(), getLocale()]);
  const user = await requireUser(["admin", "tender_officer"], locale); // evaluators are read-only
  const u = dict.uploadTender;

  return (
    <>
      <PageHeader back={{ href: `/${locale}/officer/tenders`, label: dict.nav.tenders }} title={u.title} description={u.subtitle} />
      <UploadTenderForm locale={locale} departmentId={user.role === "admin" ? user.departmentId : null} labels={u} regionNames={dict.regions} />
    </>
  );
}
