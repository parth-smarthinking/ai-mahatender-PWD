"use client";

import { startTransition, useActionState, useEffect, useRef, useState, type ReactNode } from "react";

import type { Locale } from "@/i18n/config";
import { makePdf, openEditor, type DraftState, type EditorKey } from "@/lib/draft-actions";

import { FormError } from "./form-error";
import { DraftIcon } from "./icons";

const SAVE_WAIT_MS = 30_000;

/**
 * The Word editor (Collabora) in a frame. It is another program on our server: we post it a key
 * for this one document, and talk to it with messages. It saves by itself while the officer
 * types; "Make the PDF" has it save once more first, so that nothing typed is left out.
 */
export function WordEditor({
  locale,
  draftId,
  version,
  doc,
  labels,
  errors,
  title,
  tabs,
}: {
  locale: Locale;
  draftId: string;
  version: number;
  doc: "dtp" | "notice";
  labels: { frame: string; makePdf: string; saving: string; making: string; opening: string; notSaved: string; retry: string };
  errors: Record<NonNullable<DraftState["error"]>, string>;
  title: ReactNode;
  tabs: ReactNode;
}) {
  const [key, setKey] = useState<EditorKey>();
  const [problem, setProblem] = useState<DraftState>();
  const [attempt, setAttempt] = useState(0);
  const [ready, setReady] = useState(false);
  const [saving, setSaving] = useState(false);
  const [notSaved, setNotSaved] = useState(false);
  const [state, make, making] = useActionState(makePdf, {});
  const form = useRef<HTMLFormElement>(null);
  const frame = useRef<HTMLIFrameElement>(null);
  const saved = useRef<(ok: boolean) => void>(undefined);

  useEffect(() => {
    let gone = false;
    openEditor(draftId, version, doc, locale).then(
      (answer) => {
        if (gone) return;
        if (answer.key) setKey(answer.key);
        else setProblem(answer);
      },
      () => !gone && setProblem({ error: "offline" }),
    );
    return () => {
      gone = true;
    };
  }, [draftId, version, doc, locale, attempt]);

  useEffect(() => {
    if (!key) return;
    const origin = new URL(key.url).origin;
    const tell = (MessageId: string, Values?: object) =>
      frame.current?.contentWindow?.postMessage(JSON.stringify({ MessageId, SendTime: Date.now(), Values }), origin);
    function hear(event: MessageEvent) {
      if (event.origin !== origin || event.source !== frame.current?.contentWindow || typeof event.data !== "string") return;
      let said: { MessageId?: string; Values?: { Status?: string; success?: boolean; result?: string } };
      try {
        said = JSON.parse(event.data);
      } catch {
        return;
      }
      if (said.MessageId === "App_LoadingStatus" && said.Values?.Status === "Frame_Ready") tell("Host_PostmessageReady");
      if (said.MessageId === "App_LoadingStatus" && said.Values?.Status === "Document_Loaded") setReady(true);
      // "unmodified": there was nothing left to save
      if (said.MessageId === "Action_Save_Resp") saved.current?.(said.Values?.success !== false || said.Values?.result === "unmodified");
    }
    window.addEventListener("message", hear);
    form.current?.submit();
    return () => window.removeEventListener("message", hear);
  }, [key]);

  async function saveAndMake() {
    if (!key) return;
    setSaving(true);
    setNotSaved(false);
    const ok = await new Promise<boolean>((done) => {
      const late = setTimeout(() => done(false), SAVE_WAIT_MS);
      saved.current = (good) => {
        clearTimeout(late);
        done(good);
      };
      const Values = { DontTerminateEdit: true, DontSaveIfUnmodified: true, Notify: true };
      frame.current?.contentWindow?.postMessage(JSON.stringify({ MessageId: "Action_Save", SendTime: Date.now(), Values }), new URL(key.url).origin);
    });
    saved.current = undefined;
    setSaving(false);
    if (!ok) {
      setNotSaved(true);
      return;
    }
    const data = new FormData();
    data.set("locale", locale);
    data.set("draft_id", draftId);
    data.set("version", String(version));
    data.set("doc", doc);
    startTransition(() => make(data));
  }

  const busy = saving || making;
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        {title}
        {tabs}
        <button type="button" onClick={saveAndMake} disabled={!ready || busy} className="pk-btn h-11">
          <DraftIcon name="makePaper" /> {saving ? labels.saving : making ? labels.making : labels.makePdf}
        </button>
      </div>
      {notSaved && (
        <p role="alert" className="pk-note pk-note-red">
          <DraftIcon name="warning" /> {labels.notSaved}
        </p>
      )}
      {!busy && <FormError state={state} errors={errors} />}
      {problem ? (
        <div className="flex flex-col items-start gap-3">
          <FormError state={problem} errors={errors} />
          <button
            type="button"
            className="pk-btn2"
            onClick={() => {
              setProblem(undefined);
              setAttempt((n) => n + 1);
            }}
          >
            {labels.retry}
          </button>
        </div>
      ) : (
        <div className="dr-word" aria-busy={!ready || busy}>
          {!ready && (
            <p role="status" className="text-[0.8125rem] text-muted-foreground">
              {labels.opening}
            </p>
          )}
          {key && (
            <form ref={form} action={key.url} method="post" target="word-editor" hidden>
              <input type="hidden" name="access_token" value={key.token} />
              <input type="hidden" name="access_token_ttl" value={key.ttl} />
              <input type="hidden" name="ui_defaults" value="UIMode=tabbed;UITheme=light;TextSidebar=false" />
            </form>
          )}
          <iframe ref={frame} name="word-editor" title={labels.frame} allow="clipboard-read *; clipboard-write *" />
        </div>
      )}
    </>
  );
}
