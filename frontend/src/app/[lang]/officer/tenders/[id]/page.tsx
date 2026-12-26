import { notFound } from "next/navigation";

import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getCurrentUser } from "@/lib/auth";
import { getTender } from "@/lib/data";

import { Bidders } from "./bidders";
import { TenderDocuments } from "./tender-documents";

export async function generateMetadata({ params }: PageProps<"/[lang]/officer/tenders/[id]">) {
  const tender = await getTender((await params).id);
  return { title: tender?.reference ?? (await getDictionary()).tenders.title };
}

/** One tender: its bidders (Overview and Bidders show the same list), or its own documents. */
export default async function TenderPage({ params, searchParams }: PageProps<"/[lang]/officer/tenders/[id]">) {
  const { id } = await params;
  const [locale, tender, user, { view }] = await Promise.all([getLocale(), getTender(id), getCurrentUser(), searchParams]);
  if (!tender) notFound(); // unknown, or another department's tender (the backend says 404)
  const isOfficer = user?.role === "admin" || user?.role === "tender_officer";
  if (view === "documents") return <TenderDocuments tender={tender} locale={locale} canEdit={isOfficer} />;
  const isOpen = !["cancelled", "awarded"].includes(tender.status);
  return <Bidders tender={tender} locale={locale} canAdd={isOfficer && isOpen} active={view === "bidders" ? "bidders" : "overview"} />;
}
