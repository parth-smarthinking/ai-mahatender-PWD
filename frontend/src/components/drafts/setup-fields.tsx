"use client";

import { useState } from "react";

import type { SetupOptions } from "@/lib/drafts-api";
import { fill } from "@/lib/format";

import { DraftIcon } from "./icons";
import { WorkChips } from "./work-chips";

export interface SetupLabels {
  division: string;
  office: string;
  chooseDivision: string;
  chooseOffice: string;
  works: string;
  worksHint: string;
  picked: string;
  pickOne: string;
  pickOther: string;
  manpower: string;
}

/** The choices of a setup. A division with one office has it picked already. */
export function useSetup(options: SetupOptions[], initial: { division: string; office: string; works: string[] }) {
  const [division, setDivision] = useState(initial.division);
  const [office, setOffice] = useState(initial.office);
  const [works, setWorks] = useState(initial.works);
  const chosen = options.find((o) => o.division === division);
  const place = chosen?.offices.find((o) => o.key === office) ?? (chosen?.offices.length === 1 ? chosen.offices[0] : undefined);
  // A maintenance contract alone is not a tender: it needs the kind of work that is maintained
  const picked = (chosen?.work_types ?? []).filter((w) => works.includes(w.key));
  const alone = picked.length > 0 && picked.every((w) => !w.sub_work);
  return {
    options,
    chosen,
    alone,
    picked,
    place,
    works,
    ready: !!chosen?.template_key || (!!place && works.length > 0 && !alone),
    pickDivision: (key: string) => {
      setDivision(key);
      setOffice("");
      setWorks([]); // each division has its own kinds of work
    },
    pickOffice: setOffice,
    toggle: (key: string) => setWorks((now) => (now.includes(key) ? now.filter((w) => w !== key) : [...now, key])),
  };
}

/**
 * Division, office and kinds of work, for a new tender and for changing the setup of one. The
 * kinds of work are sent in the order they were picked: the DTP prints them in that order.
 */
export function SetupFields({ setup, fixedDivision, labels }: { setup: ReturnType<typeof useSetup>; fixedDivision: boolean; labels: SetupLabels }) {
  const { options, chosen, place, works, alone, picked } = setup;
  const older = !!chosen?.template_key; // no offices and kinds of work to choose yet
  return (
    <>
      {chosen?.template_key && <input type="hidden" name="template_key" value={chosen.template_key} />}
      <input type="hidden" name="division" value={chosen?.division ?? ""} />
      <input type="hidden" name="dtp_format" value={place?.format ?? ""} />
      {works.map((key) => (
        <input key={key} type="hidden" name="work_types" value={key} />
      ))}

      <div className="grid gap-3.5 sm:grid-cols-2">
        <label className="pk-label">
          {labels.division}
          <select suppressHydrationWarning value={chosen?.division ?? ""} disabled={fixedDivision} onChange={(e) => setup.pickDivision(e.target.value)} className="pk-input">
            <option value="" disabled>{labels.chooseDivision}</option>
            {options.map((o) => (
              <option key={o.division} value={o.division}>{o.title}</option>
            ))}
          </select>
        </label>
        {!older && <label className="pk-label">
          {labels.office}
          <select suppressHydrationWarning name="office" value={place?.key ?? ""} disabled={!chosen} onChange={(e) => setup.pickOffice(e.target.value)} className="pk-input">
            <option value="" disabled>{labels.chooseOffice}</option>
            {chosen?.offices.map((o) => (
              <option key={o.key} value={o.key}>{o.name}</option>
            ))}
          </select>
        </label>}
      </div>

      {chosen && !older && (
        <fieldset className="flex min-w-0 flex-col gap-2.5">
          <legend className="contents">
            <span className="dr-listHead">
              {labels.works}
              <i aria-hidden />
              <span className="pk-chip pk-navy">{fill(labels.picked, { n: works.length })}</span>
            </span>
          </legend>
          <p className="pk-hint">{labels.worksHint}</p>
          <div className="dr-works">
            {chosen.work_types.map((w) => {
              const on = works.includes(w.key);
              return (
                <label key={w.key} className="dr-work" data-on={on}>
                  <input suppressHydrationWarning type="checkbox" checked={on} onChange={() => setup.toggle(w.key)} className="sr-only" />
                  <span className="dr-tickBox" aria-hidden>
                    {on && <DraftIcon name="tick" size={0.75} />}
                  </span>
                  <span className="min-w-0 flex-1 break-words">
                    {w.title}
                    {w.manpower && <small>{labels.manpower}</small>}
                  </span>
                </label>
              );
            })}
          </div>
          <p role="status" className="flex flex-wrap items-center gap-1.5 text-[0.8125rem] text-muted-foreground">
            {works.length === 0 ? labels.pickOne : alone ? fill(labels.pickOther, { works: picked.map((w) => w.title).join(", ") }) : <WorkChips works={works.map((key) => ({ key, title: chosen.work_types.find((w) => w.key === key)?.title ?? key }))} />}
          </p>
        </fieldset>
      )}
    </>
  );
}
