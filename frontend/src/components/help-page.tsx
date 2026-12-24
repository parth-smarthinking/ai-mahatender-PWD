import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getHelpAnswers } from "@/lib/data";
import { tr } from "@/lib/format";

import { HelpChat } from "./help-chat";
import { PageHeader } from "./page-header";

/** Same help page for officers and bidders. */
export async function HelpPage() {
  const [dict, locale, answers] = await Promise.all([getDictionary(), getLocale(), getHelpAnswers()]);
  return (
    <>
      <PageHeader title={dict.help.title} description={dict.help.subtitle} />
      <HelpChat
        entries={answers.map((a) => ({
          id: a.id,
          keywords: a.keywords,
          question: tr(a.question, locale),
          answer: tr(a.answer, locale),
          source: a.source,
        }))}
        labels={dict.help}
      />
    </>
  );
}
