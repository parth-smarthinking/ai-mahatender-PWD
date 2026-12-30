"use client";

import { useState } from "react";

export interface MeetingLabels {
  no: string;
  yes: string;
  when: string;
  place: string;
}

const NO = "Not Applicable"; // printed like this in the documents
const HELD = /^(\d{2})\.(\d{2})\.(\d{4}) at (\d{2})\.(\d{2}) Hours, (.*)$/;

/** "05.01.2027 at 11.00 Hours, Room 2" -> its parts. Words in another form stay in the box of the place. */
function read(value: string): { held: boolean; when: string; place: string } {
  const text = value.trim();
  if (!text || text.toLowerCase() === NO.toLowerCase()) return { held: false, when: "", place: "" };
  const m = HELD.exec(text);
  return m ? { held: true, when: `${m[3]}-${m[2]}-${m[1]}T${m[4]}:${m[5]}`, place: m[6] } : { held: true, when: "", place: text };
}

function written(when: string, place: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(when);
  return m ? `${m[3]}.${m[2]}.${m[1]} at ${m[4]}.${m[5]} Hours, ${place.trim()}` : place.trim();
}

/** Whether a conference is held and, if so, when and where. It travels as the one line the documents print. */
export function Meeting({ id, name, value, maxLength, invalid, labels }: { id: string; name: string; value: string; maxLength: number; invalid: boolean; labels: MeetingLabels }) {
  const [now, setNow] = useState(() => read(value));
  // Untouched, the value goes back exactly as it came
  const [touched, setTouched] = useState(false);
  const change = (next: Partial<typeof now>) => {
    setTouched(true);
    setNow((n) => ({ ...n, ...next }));
  };
  const text = !touched ? value : now.held ? written(now.when, now.place) : NO;
  return (
    <div className="flex w-full min-w-0 flex-col gap-3">
      <input type="hidden" name={name} value={text} />
      <select
        id={id}
        value={now.held ? "yes" : "no"}
        onChange={(e) => change({ held: e.target.value === "yes" })}
        aria-invalid={invalid || undefined}
        aria-describedby={`${id}-note`}
        suppressHydrationWarning
        className="pk-input dr-short"
      >
        <option value="no">{labels.no}</option>
        <option value="yes">{labels.yes}</option>
      </select>
      {now.held && (
        <>
          <label className="pk-label">
            {labels.when}
            <input type="datetime-local" required value={now.when} onChange={(e) => change({ when: e.target.value })} suppressHydrationWarning className="pk-input dr-short" />
          </label>
          <label className="pk-label">
            {labels.place}
            <input required value={now.place} maxLength={maxLength - 28} onChange={(e) => change({ place: e.target.value })} autoComplete="off" suppressHydrationWarning className="pk-input" />
          </label>
        </>
      )}
    </div>
  );
}
