"use client";

import { AlertCircle, Eye, EyeOff, Loader2, LogIn } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useActionState, useState, useSyncExternalStore, type FormEvent } from "react";

import type { Locale } from "@/i18n/config";
import { login, type LoginState } from "@/lib/auth-actions";
import { cn } from "@/lib/utils";

import { s } from "./home/styles";

const input =
  "h-12 w-full min-w-0 rounded-xl border border-[#bdbab3] bg-white px-3.5 text-base font-normal text-foreground shadow-[inset_0_1px_2px_rgb(15_23_42/6%)]";
const label = "text-[0.9375rem] font-semibold";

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
    <form key={remembered} action={action} onSubmit={onSubmit} className="space-y-5">
      <input type="hidden" name="locale" value={locale} />
      <input type="hidden" name="next" value={next} />

      {problem && (
        <p role="alert" className="rg-box rg-red flex items-start gap-2 rounded-xl">
          <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
          {labels.errors[problem]}
        </p>
      )}

      <div>
        <label htmlFor="email" className={label}>
          {labels.email}
        </label>
        <p id="email-hint" className="text-[0.8125rem] text-muted-foreground">
          {labels.emailHint}
        </p>
        <input
          suppressHydrationWarning
          id="email"
          name="email"
          type="email"
          autoComplete="username"
          required
          aria-describedby="email-hint"
          defaultValue={state.email ?? remembered}
          className={cn(input, "mt-2")}
        />
      </div>

      <div>
        <label htmlFor="password" className={label}>
          {labels.password}
        </label>
        <div className="relative mt-2">
          <input
            suppressHydrationWarning
            id="password"
            name="password"
            type={show ? "text" : "password"}
            autoComplete="current-password"
            required
            className={cn(input, "pr-12")}
          />
          <button
            suppressHydrationWarning
            type="button"
            aria-label={`${show ? labels.hide : labels.show}: ${labels.password}`}
            title={show ? labels.hide : labels.show}
            onClick={() => setShow((on) => !on)}
            className="absolute top-1/2 right-1.5 grid size-9 -translate-y-1/2 place-items-center rounded-lg text-muted-foreground hover:bg-muted"
          >
            {show ? <EyeOff className="size-5" aria-hidden /> : <Eye className="size-5" aria-hidden />}
          </button>
        </div>
      </div>

      <label className="flex cursor-pointer items-start gap-3 text-sm leading-snug">
        <input
          suppressHydrationWarning
          type="checkbox"
          name="remember"
          defaultChecked={Boolean(remembered)}
          className="size-[1.15rem] shrink-0 cursor-pointer accent-primary"
        />
        {labels.remember}
      </label>

      <button suppressHydrationWarning type="submit" disabled={pending} className={cn(s.btn, s.btnPrimary, "w-full disabled:opacity-70")}>
        {pending ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <LogIn className="size-5" aria-hidden />}
        {pending ? labels.signingIn : labels.submit}
      </button>
    </form>
  );
}
