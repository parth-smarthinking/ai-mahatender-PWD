import { Crumbs, RegisterTitle } from "@/components/register";
import { UploadTenderForm } from "@/components/upload-tender-form";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { requireUser } from "@/lib/auth";

export async function generateMetadata() {
  return { title: (await getDictionary()).uploadTender.title };
}

/** A tender made outside this system, from its own papers (DTP, notice, BOQ). */
export default async function UploadTenderPage() {
  const [dict, locale] = await Promise.all([getDictionary(), getLocale()]);
  const user = await requireUser(["admin", "tender_officer"], locale); // evaluators are read-only
  const u = dict.uploadTender;
  const drafts = `/${locale}/officer/drafts`;

  return (
    <div className="flex flex-col gap-4">
      <Crumbs label={dict.crumbs.label} back={{ href: drafts, label: dict.crumbs.back }} items={[{ label: dict.nav.drafts, href: drafts }, { label: u.crumb }]} />
      <RegisterTitle title={u.title} text={u.subtitle} />
      <UploadTenderForm
        locale={locale}
        departmentId={user.role === "admin" ? user.departmentId : null}
        office={user.office?.[locale] ?? u.allDivisions}
        labels={u}
        regionNames={dict.regions}
      />
    </div>
  );
}
