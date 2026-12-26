"use client";

import { useActionState, useState } from "react";

import type { Locale } from "@/i18n/config";
import { createDraft, type DraftState } from "@/lib/draft-actions";

import { useChosenTemplate } from "./chosen-template";
import { FormError } from "./form-error";
import { DraftIcon } from "./icons";
import { submitWithoutReset } from "./submit";
import { useSpeech, type SpeechNote } from "./use-speech";

/**
 * The second way to start: type or speak the details, and the AI fills what it can (10-20 s)
 * in the form of the chosen template. The officer then walks the same steps to check it.
 * Spoken words are ADDED to the box, so a misheard number can be corrected before it is read.
 */
export function DescribeWork({
  locale,
  aiOn,
  labels,
  errors,
}: {
  locale: Locale;
  aiOn: boolean | undefined; // undefined: not known, the answer to the first try tells
  labels: {
    title: string;
    on: string;
    off: string;
    tag: string;
    text: string;
    placeholder: string;
    textLabel: string;
    read: string;
    reading: string;
    aiOff: string;
    noOffice: string;
    pickFirst: string;
    mic: Record<"start" | "stop" | "recording" | "transcribing" | SpeechNote, string>;
  };
  errors: Record<NonNullable<DraftState["error"]>, string>;
}) {
  const [state, action, pending] = useActionState(createDraft, {});
  const [template] = useChosenTemplate();
  const [text, setText] = useState("");
  const { mode, note, clock, start, stop } = useSpeech((heard) => setText((t) => (t.trim() ? `${t.trim()}\n${heard}` : heard)));

  const off = aiOn === false || !!state.aiOff;
  const status = state.aiOff
    ? labels.aiOff
    : pending
      ? labels.reading
      : mode === "recording"
        ? labels.mic.recording
        : mode === "transcribing"
          ? labels.mic.transcribing
          : note
            ? labels.mic[note]
            : text.trim() && !template
              ? labels.pickFirst
              : "";

  return (
    <section aria-labelledby="describe" className="pk-card dr-describe">
      <div className="flex items-center gap-3">
        <span className="pk-icon pk-icon-violet">
          <DraftIcon name="spark" />
        </span>
        <div className="min-w-0 flex-1">
          <h2 id="describe" className="text-[0.875rem] font-bold tracking-normal">
            {labels.title}
          </h2>
          {(off || aiOn) && <div className="text-[0.75rem] font-semibold text-[#5b4bc4]">{off ? labels.off : labels.on}</div>}
        </div>
        <span className="pk-chip pk-violet">{labels.tag}</span>
      </div>
      <p className="text-[0.8125rem] leading-[1.55] text-[#4a4844]">{labels.text}</p>
      <form onSubmit={submitWithoutReset(action)} className="flex flex-col gap-3">
        <input type="hidden" name="locale" value={locale} />
        <input type="hidden" name="template_key" value={template} />
        <textarea
          suppressHydrationWarning
          name="text"
          rows={3}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={labels.placeholder}
          aria-label={labels.textLabel}
          disabled={pending || off}
        />
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={mode === "recording" ? stop : start}
            disabled={off || pending || mode === "transcribing"}
            className="pk-btn2 dr-low"
          >
            <DraftIcon name="mic" /> {mode === "recording" ? `${labels.mic.stop} · ${clock}` : labels.mic.start}
          </button>
          <button type="submit" name="mode" value="ai" disabled={off || pending || !template || !text.trim()} className="pk-btn dr-btnAi h-9">
            <DraftIcon name="spark" /> {labels.read}
          </button>
        </div>
        <p role="status" className="pk-hint empty:hidden">
          {status}
        </p>
        <FormError state={state} errors={errors} />
        {state.noOffice && <p className="pk-hint">{labels.noOffice}</p>}
      </form>
    </section>
  );
}
