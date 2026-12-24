"use client";

import { AlertCircle, Loader2, Mic, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

export interface SpeechLabels {
  start: string;
  stop: string;
  recording: string;
  transcribing: string;
  added: string;
  noMic: string;
  failed: string;
  aiOff: string;
  tooLong: string;
}

type Mode = "idle" | "recording" | "transcribing";
type Note = "added" | "noMic" | "failed" | "aiOff" | "tooLong" | null;

/**
 * The tender details box, with an optional microphone.
 * Speaking: the browser records (MediaRecorder), we send the audio to our /api/drafts/transcribe
 * route, and the text is ADDED to the box. It stays editable, so the officer can fix a
 * misheard number before the AI reads it. The recording itself is not stored anywhere.
 */
export function SpeechText({
  name,
  label,
  placeholder,
  defaultValue = "",
  labels,
  disabled,
}: {
  name: string;
  label: string;
  placeholder: string;
  defaultValue?: string;
  labels: SpeechLabels;
  disabled?: boolean;
}) {
  const [text, setText] = useState(defaultValue);
  const [mode, setMode] = useState<Mode>("idle");
  const [note, setNote] = useState<Note>(null);
  const [seconds, setSeconds] = useState(0);
  const recorder = useRef<MediaRecorder | null>(null);
  const chunks = useRef<Blob[]>([]);

  // Show how long we've been recording
  useEffect(() => {
    if (mode !== "recording") return;
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, [mode]);

  async function transcribe(audio: Blob) {
    setMode("transcribing");
    const body = new FormData();
    body.append("audio", audio, audio.type.includes("mp4") ? "speech.m4a" : "speech.webm");
    try {
      const res = await fetch("/api/drafts/transcribe", { method: "POST", body });
      if (res.status === 409) return setNote("aiOff");
      if (res.status === 413) return setNote("tooLong");
      if (!res.ok) return setNote("failed");
      const { text: heard } = (await res.json()) as { text: string };
      setText((current) => (current.trim() ? `${current.trim()}\n${heard}` : heard));
      setNote("added");
    } catch {
      setNote("failed");
    } finally {
      setMode("idle");
    }
  }

  async function start() {
    setNote(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const type = ["audio/webm", "audio/mp4"].find((t) => MediaRecorder.isTypeSupported(t));
      const rec = new MediaRecorder(stream, type ? { mimeType: type } : undefined);
      chunks.current = [];
      rec.ondataavailable = (e) => {
        if (e.data.size > 0) chunks.current.push(e.data);
      };
      rec.onstop = () => {
        stream.getTracks().forEach((t) => t.stop()); // turn the microphone light off
        void transcribe(new Blob(chunks.current, { type: rec.mimeType }));
      };
      rec.start();
      recorder.current = rec;
      setSeconds(0);
      setMode("recording");
    } catch {
      setNote("noMic"); // no microphone, not https/localhost, or permission refused
    }
  }

  const clock = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <label htmlFor={name} className="text-[15px] font-medium">
          {label}
        </label>
        {mode === "recording" ? (
          <Button type="button" variant="destructive" onClick={() => recorder.current?.stop()}>
            <Square className="size-4" aria-hidden />
            {labels.stop} · {clock}
          </Button>
        ) : (
          <Button type="button" variant="outline" onClick={start} disabled={disabled || mode === "transcribing"}>
            {mode === "transcribing" ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Mic className="size-4" aria-hidden />}
            {labels.start}
          </Button>
        )}
      </div>
      <Textarea
        id={name}
        name={name}
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder={placeholder}
        disabled={disabled}
        className="min-h-40 text-[15px] leading-relaxed md:text-[15px]"
      />
      <div aria-live="polite" className="min-h-5 text-sm">
        {mode === "recording" && (
          <p className="flex items-center gap-2 text-danger">
            <span className="size-2.5 animate-pulse rounded-full bg-danger" aria-hidden />
            {labels.recording}
          </p>
        )}
        {mode === "transcribing" && <p className="text-muted-foreground">{labels.transcribing}</p>}
        {mode === "idle" && note === "added" && <p className="text-success">{labels.added}</p>}
        {mode === "idle" && note && note !== "added" && (
          <p className="flex items-start gap-2 text-danger">
            <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
            {labels[note]}
          </p>
        )}
      </div>
    </div>
  );
}
