/*
  POST /api/drafts/transcribe: the officer's voice recording -> text (feature D).
  The browser records with MediaRecorder and sends the audio here; we forward it to FastAPI
  with the login token. The backend turns it into text and does not keep the recording.
  The text goes into an editable box, so the officer can correct it before the AI reads it.
*/

import { ApiError, apiRaw } from "@/lib/api";
import { getFreshToken } from "@/lib/auth";

const MAX_BYTES = 20 * 1024 * 1024; // the backend's limit too

export async function POST(request: Request) {
  if (!(await getFreshToken())) return Response.json({ detail: "Not signed in" }, { status: 401 });

  const form = await request.formData();
  const audio = form.get("audio");
  if (!(audio instanceof File) || audio.size === 0) return Response.json({ detail: "No recording" }, { status: 400 });
  if (audio.size > MAX_BYTES) return Response.json({ detail: "Recording too long" }, { status: 413 });

  const outgoing = new FormData();
  outgoing.append("audio", audio, audio.name || "speech.webm");
  const token = await getFreshToken(); // asked again: a slow upload can outlast the token
  try {
    const res = await apiRaw("/tender-drafts/transcribe", { method: "POST", body: outgoing, token });
    // Pass FastAPI's answer ({text}, or its error; 409 = AI is off) straight back
    return new Response(res.body, { status: res.status, headers: { "Content-Type": "application/json" } });
  } catch (err) {
    if (err instanceof ApiError) return Response.json({ detail: err.detail }, { status: 502 });
    throw err;
  }
}
