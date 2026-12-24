import { HelpPage } from "@/components/help-page";
import { getDictionary } from "@/i18n/dictionaries";

export async function generateMetadata() {
  return { title: (await getDictionary()).help.title };
}

export default function OfficerHelp() {
  return <HelpPage officer />;
}
