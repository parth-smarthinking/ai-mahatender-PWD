import Form from "next/form";
import Link from "next/link";

import type { HelpAnswer } from "@/dummy-data";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getHelpAnswers } from "@/lib/data";
import { fill, tr } from "@/lib/format";
import { HELP_TOPICS, officerHelpAnswers } from "@/lib/officer-help";

import { RegisterTitle } from "./register";

import "./help.css";

/** English keywords match as whole words ("rate" is not in "generate"), also in the plural. */
function has(question: string, keyword: string): boolean {
  if (/^[\w ]+$/.test(keyword)) return new RegExp(`\\b${keyword}(s|es)?\\b`, "i").test(question);
  return question.includes(keyword);
}

/** The answers whose keywords, or whose own words, are in what was typed: the best match first. */
function search(question: string, answers: HelpAnswer[]): HelpAnswer[] {
  const typed = question.toLowerCase();
  const score = (a: HelpAnswer) => {
    const own = [a.question.en, a.question.mr].some((q) => q.toLowerCase().includes(typed));
    return a.keywords.filter((k) => has(question, k)).length + (own ? 10 : 0);
  };
  return answers
    .map((a) => ({ a, n: score(a) }))
    .filter(({ n }) => n > 0)
    .sort((x, y) => y.n - x.n)
    .map(({ a }) => a);
}

/**
 * Help from a fixed library (lib/officer-help.ts), no AI: the common questions, the questions
 * of a topic (?topic=), or those that match the words typed (?q=).
 */
export async function HelpPage({ q = "", topic, officer = false }: { q?: string; topic?: string; officer?: boolean }) {
  const [dict, locale, forBidders] = await Promise.all([getDictionary(), getLocale(), getHelpAnswers()]);
  const h = dict.help;
  const page = `/${locale}/officer/help`;
  const chosen = HELP_TOPICS.find((t) => t === topic);
  const typed = q.trim().slice(0, 200);

  const [heading, answers] = typed
    ? [fill(h.answersFor, { q: typed }), search(typed, [...officerHelpAnswers, ...forBidders])]
    : chosen
      ? [h.topics[chosen].title, officerHelpAnswers.filter((a) => a.topic === chosen)]
      : [h.common, officer ? officerHelpAnswers.filter((a) => a.common) : forBidders];

  return (
    <div className="hp-page">
      <RegisterTitle title={h.title} text={h.subtitle} />
      {officer && (
        <>
          <Form role="search" action={page} className="hp-search">
            <input suppressHydrationWarning key={typed} type="search" name="q" defaultValue={typed} aria-label={h.search} placeholder={h.placeholder} maxLength={200} />
            <button type="submit" className="rg-btn">
              {dict.common.search}
            </button>
          </Form>
          <nav aria-label={h.topicList} className="hp-topics">
            {HELP_TOPICS.map((t) => (
              <Link key={t} href={`${page}?topic=${t}`} aria-current={!typed && t === chosen ? "page" : undefined} className="rg-section hp-topic">
                <b>{h.topics[t].title}</b>
                <span>{h.topics[t].text}</span>
              </Link>
            ))}
          </nav>
        </>
      )}
      <section aria-labelledby="questions" className="rg-section hp-questions">
        <div className="rg-head">
          <h2 id="questions">{heading}</h2>
        </div>
        {answers.length === 0 && <p>{h.fallback}</p>}
        {answers.map((a, i) => (
          <details key={`${heading}-${a.id}`} open={i === 0}>
            <summary>{tr(a.question, locale)}</summary>
            <p>
              {tr(a.answer, locale)}
              {a.source && `\n${h.source}: ${a.source}`}
            </p>
          </details>
        ))}
      </section>
      <section className="rg-section hp-desk">
        <h2>{h.stillNeed}</h2>
        <span>
          {h.desk}: <b>{dict.portal.footer.phone}</b>
        </span>
        <span>
          {h.email}: <b>{dict.portal.footer.email}</b>
        </span>
        <span>{h.hours}</span>
      </section>
    </div>
  );
}
