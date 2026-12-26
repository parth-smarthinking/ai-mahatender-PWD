"use client";

import { useSearchParams } from "next/navigation";
import { useActionState, useState, useSyncExternalStore, type FormEvent } from "react";

import type { Locale } from "@/i18n/config";
import { login, type LoginState } from "@/lib/auth-actions";

const input = "h-[2.625rem] w-full min-w-0 rounded-[0.25rem] border border-[#bdbab3] bg-white px-2.5 text-[0.875rem] font-normal text-foreground";
const label = "flex flex-col gap-[0.3125rem] text-[0.75rem] font-bold text-[#3a3935]";

// "Keep me signed in" keeps the EMAIL in this browser's storage (never the password: the
// browser's own password manager offers to save that, thanks to the autocomplete names
// below). Storage may be blocked; then nothing is remembered and the form still works.
const EMAIL_KEY = "mt-remember-email";
function readRemembered(): string {
  try {
    return localStorage.getItem(EMAIL_KEY) ?? "";
  } catch {
    return "";
  }
}
function writeRemembered(email: string | null) {
  try {
    if (email) localStorage.setItem(EMAIL_KEY, email);
    else localStorage.removeItem(EMAIL_KEY);
  } catch {}
}
const noSubscribe = () => () => {};

/**
 * Sign-in form. `useActionState` runs the `login` Server Action and gives back its
 * result (an error key) plus a "pending" flag for the button, with no fetch code here.
 */
export function LoginForm({
  locale,
  labels,
}: {
  locale: Locale;
  labels: {
    email: string;
    emailHint: string;
    password: string;
    show: string;
    hide: string;
    submit: string;
    signingIn: string;
    remember: string;
    errors: Record<NonNullable<LoginState["error"]>, string>;
  };
}) {
  const [state, action, pending] = useActionState(login, {});
  const [show, setShow] = useState(false);
  const query = useSearchParams();
  const next = query.get("next") ?? "";
  // Someone came by a link for bidders, whose side is not open in the pilot
  const problem = state.error ?? (query.get("for") === "bidder" ? "bidderOff" : undefined);
  // The remembered email, read after the page loads ("" on the server).
  const remembered = useSyncExternalStore(noSubscribe, readRemembered, () => "");

  function onSubmit(e: FormEvent<HTMLFormElement>) {
    const data = new FormData(e.currentTarget);
    writeRemembered(data.get("remember") ? String(data.get("email") ?? "").trim() : null);
  }

  return (
    // key: re-create the fields once the remembered email is known, so they start filled
    <form key={remembered} action={action} onSubmit={onSubmit} className="flex flex-col gap-[1.125rem]">
      <input type="hidden" name="locale" value={locale} />
      <input type="hidden" name="next" value={next} />

      {problem && (
        <p role="alert" className="rg-box rg-red">
          {labels.errors[problem]}
        </p>
      )}

      <label className={label}>
        {labels.email}
        <span className="font-normal text-muted-foreground">{labels.emailHint}</span>
        <input suppressHydrationWarning name="email" type="email" autoComplete="username" required defaultValue={state.email ?? remembered} className={input} />
      </label>

      <div className={label}>
        <label htmlFor="password">{labels.password}</label>
        <span className="flex gap-1.5">
          <input suppressHydrationWarning id="password" name="password" type={show ? "text" : "password"} autoComplete="current-password" required className={input} />
          <button suppressHydrationWarning type="button" aria-pressed={show} onClick={() => setShow((s) => !s)} className="rg-btn2 h-10 px-3 text-[0.75rem]">
            {show ? labels.hide : labels.show}
          </button>
        </span>
      </div>

      <label className="flex items-start gap-2 text-[0.8125rem] text-[#3a3935]">
        <input suppressHydrationWarning type="checkbox" name="remember" defaultChecked={Boolean(remembered)} className="mt-0.5 ml-1 size-4 shrink-0 accent-primary" />
        {labels.remember}
      </label>

      <button suppressHydrationWarning type="submit" disabled={pending} className="rg-btn h-[2.625rem] text-[0.875rem] font-bold">
        {pending ? labels.signingIn : labels.submit}
      </button>
    </form>
  );
}
