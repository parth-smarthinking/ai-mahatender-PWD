import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getHelpAnswers } from "@/lib/data";
import { tr } from "@/lib/format";
import { officerHelpAnswers } from "@/lib/officer-help";

import { HelpChat } from "./help-chat";
import { PageHeader } from "./page-header";

/** Same help page for officers and bidders; officers get the answers about this app first. */
export async function HelpPage({ officer = false }: { officer?: boolean }) {
  const [dict, locale, answers] = await Promise.all([getDictionary(), getLocale(), getHelpAnswers()]);
  return (
    <>
      <PageHeader title={dict.help.title} description={dict.help.subtitle} />
      <HelpChat
        entries={[...(officer ? officerHelpAnswers : []), ...answers].map((a) => ({
          id: a.id,
          keywords: a.keywords,
          question: tr(a.question, locale),
          answer: tr(a.answer, locale),
          source: a.source,
          forBidders: officer && answers.includes(a),
        }))}
        labels={dict.help}
      />
    </>
  );
}
