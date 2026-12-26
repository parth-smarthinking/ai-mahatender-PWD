import { HelpPage } from "@/components/help-page";
import { getDictionary } from "@/i18n/dictionaries";

export async function generateMetadata() {
  return { title: (await getDictionary()).help.title };
}

export default async function OfficerHelp({ searchParams }: PageProps<"/[lang]/officer/help">) {
  const { q, topic } = await searchParams;
  return <HelpPage officer q={typeof q === "string" ? q : undefined} topic={typeof topic === "string" ? topic : undefined} />;
}
