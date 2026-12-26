import type { LetterText } from "@/lib/shortfall-api";

/** The letter to the bidder as the Word and PDF files say it: always English. */
export function LetterPaper({ letter, waiting }: { letter: LetterText | null; waiting: string }) {
  if (!letter) return <article className="bd-letter" aria-busy>{waiting}</article>;
  const said = new Map(letter.before);
  return (
    <article className="bd-letter" lang="en">
      <div className="bd-letterHead"><b>{letter.office}</b></div>
      <div className="flex flex-wrap justify-between gap-x-4 text-[0.75rem]">
        <span className="min-w-0 break-words">Letter No. {said.get("Letter No.")}</span>
        <span>Date: {said.get("Date")}</span>
      </div>
      <div>To,<br />{said.get("To")}</div>
      <div>
        <b>Subject:</b> {said.get("Subject")}<br />
        <b>Name of work:</b> {said.get("Name of work")}
      </div>
      <div>{letter.opening}</div>
      <ol>
        {letter.rows.map(([number, name, , reason, page]) => (
          <li key={number}>
            {name}{reason !== "-" && <> — {reason}</>}{page !== "-" && <> (tender: {page.toLowerCase()})</>}
          </li>
        ))}
      </ol>
      {letter.closing.map((line) => <div key={line}>{line}</div>)}
      <div className="pt-[1.125rem] text-right">
        {letter.sign.filter(Boolean).map((line, i) => <span key={i} className="block">{line}</span>)}
      </div>
    </article>
  );
}
