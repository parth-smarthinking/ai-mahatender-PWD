"use client";

import { useEffect } from "react";

const RETRY_SECONDS = 30;

/**
 * Shows nothing. While the officer types or clicks, it has the sign-in renewed in a short request
 * of its own. Every request renews it when needed, but the new cookies only arrive with the
 * answer: after half an hour in a form, that could be an upload that takes minutes.
 */
export function KeepSignedIn() {
  useEffect(() => {
    let due = 0;
    async function check() {
      if (Date.now() < due) return;
      due = Date.now() + RETRY_SECONDS * 1000;
      try {
        const res = await fetch("/api/session", { cache: "no-store" });
        if (res.status === 401) due = Infinity; // over: the next page or button leads to sign-in
        if (res.ok) due = Date.now() + Math.max(RETRY_SECONDS, (await res.json()).renewIn) * 1000;
      } catch {
        /* offline: tried again at the next key or click */
      }
    }
    const events = ["pointerdown", "keydown", "focus"];
    for (const name of events) window.addEventListener(name, check, true);
    return () => {
      for (const name of events) window.removeEventListener(name, check, true);
    };
  }, []);
  return null;
}
