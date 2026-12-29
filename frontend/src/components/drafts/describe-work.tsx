"use client";

import { useState } from "react";

import { DraftIcon } from "./icons";
import { useSpeech, type SpeechNote } from "./use-speech";

export interface DescribeLabels {
  title: string;
  on: string;
  off: string;
  tag: string;
  text: string;
  placeholder: string;
  textLabel: string;
  reading: string;
  aiOff: string;
  mic: Record<"start" | "stop" | "recording" | "transcribing" | SpeechNote, string>;
}

/**
 * Part of the setup form: type or speak the details, and the AI fills what it can (10-20 s)
 * when the draft is started. The officer then walks the same steps to check it. Spoken words
 * are ADDED to the box, so a misheard number can be corrected before it is read.
 */
export function DescribeWork({ off, pending, labels }: { off: boolean; pending: boolean; labels: DescribeLabels }) {
  const [text, setText] = useState("");
  const { mode, note, clock, start, stop } = useSpeech((heard) => setText((t) => (t.trim() ? `${t.trim()}\n${heard}` : heard)));
  const status = off
    ? labels.aiOff
    : pending && text.trim()
      ? labels.reading
      : mode === "recording"
        ? labels.mic.recording
        : mode === "transcribing"
          ? labels.mic.transcribing
          : note
            ? labels.mic[note]
            : "";

  return (
    <section aria-labelledby="describe" className="dr-describe rounded-[0.875rem] border">
      <div className="flex items-center gap-3">
        <span className="pk-icon pk-icon-violet">
          <DraftIcon name="spark" />
        </span>
        <div className="min-w-0 flex-1">
          <h3 id="describe" className="text-[0.875rem] font-bold tracking-normal">
            {labels.title}
          </h3>
          <div className="text-[0.75rem] font-semibold text-[#5b4bc4]">{off ? labels.off : labels.on}</div>
        </div>
        <span className="pk-chip pk-violet">{labels.tag}</span>
      </div>
      <p className="text-[0.8125rem] leading-[1.55] text-[#4a4844]">{labels.text}</p>
      {/* Switched off (disabled), the box is not sent, so the draft starts without the AI */}
      <textarea
        suppressHydrationWarning
        name="text"
        rows={3}
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder={labels.placeholder}
        aria-label={labels.textLabel}
        readOnly={pending}
        disabled={off}
      />
      <div>
        <button
          type="button"
          onClick={mode === "recording" ? stop : start}
          disabled={off || pending || mode === "transcribing"}
          className="pk-btn2 dr-low"
        >
          <DraftIcon name="mic" /> {mode === "recording" ? `${labels.mic.stop} · ${clock}` : labels.mic.start}
        </button>
      </div>
      <p role="status" className="pk-hint empty:hidden">
        {status}
      </p>
    </section>
  );
}
