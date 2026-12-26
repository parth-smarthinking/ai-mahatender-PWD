import { cn } from "@/lib/utils";

export interface SheetTexts {
  boq: string;
  notice: string;
  dtp: string;
  lines: string[]; // notice and estimate number, typed on the top sheet
  work: string;
  cost: string;
}

/**
 * The three documents of a tender (BOQ, notice, DTP) as sheets of paper, with the values typed
 * so far on the top one and a stamp: draft, documents made, or approved. A picture: for screen
 * readers it is one image with a sentence (`summary`).
 */
export function DocumentStack({
  sheets,
  state,
  stamp,
  summary,
  small = false,
}: {
  sheets: SheetTexts;
  state: "editing" | "generated" | "approved";
  stamp: string; // the word on the stamp
  summary: string;
  small?: boolean; // the closed pile beside the documents that were made
}) {
  const line = (width?: string) => <div className="pk-sheetLine" style={{ width }} />;
  const typed = (text: string, ink = false) => text && <span className={cn("pk-sheetText dr-typed", ink && "text-foreground")}>{text}</span>;
  return (
    <div role="img" aria-label={summary} className={cn("pk-sheets", small ? "dr-pile" : "dr-fan")}>
      <div aria-hidden className="contents">
        <div className="pk-sheetsShadow" />
        <div className="pk-sheetsIn">
          <div className="pk-sheet">
            <div className="pk-sheetHead"><i />{sheets.boq}</div>
            {line()}
            {small ? line() : <>{line("70%")}{line()}{line("55%")}</>}
          </div>
          <div className="pk-sheet">
            <div className="pk-sheetHead"><i />{sheets.notice}</div>
            {line()}
            {small ? line() : <>{line("80%")}{line()}{line("60%")}</>}
          </div>
          <div className="pk-sheet">
            <div className="pk-sheetHead"><i />{sheets.dtp}</div>
            {(small ? sheets.lines.slice(0, 1) : sheets.lines).map((l) => (
              <span key={l} className="pk-sheetText dr-typed">{l}</span>
            ))}
            {line()}
            {typed(sheets.work, true)}
            {line(small ? "70%" : "75%")}
            {typed(sheets.cost)}
            {line()}
            {!small && line("50%")}
          </div>
        </div>
        <div className="pk-stamp" data-state={state}>{stamp}</div>
      </div>
    </div>
  );
}
