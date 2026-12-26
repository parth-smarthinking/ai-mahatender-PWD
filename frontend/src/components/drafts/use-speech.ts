"use client";

import { useEffect, useRef, useState } from "react";

type Mode = "idle" | "recording" | "transcribing";
export type SpeechNote = "added" | "noMic" | "failed" | "aiOff" | "tooLong";

/**
 * Speech to text. The browser records (MediaRecorder), our /api/drafts/transcribe route turns
 * the recording into text and `onText` gets it. The recording itself is not stored anywhere.
 */
export function useSpeech(onText: (heard: string) => void) {
  const [mode, setMode] = useState<Mode>("idle");
  const [note, setNote] = useState<SpeechNote | null>(null);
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
      onText(((await res.json()) as { text: string }).text);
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
  return { mode, note, clock, start, stop: () => recorder.current?.stop() };
}
