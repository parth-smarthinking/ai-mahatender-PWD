"use client";

import { AlertCircle, Eye, EyeOff, Loader2, LogIn } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useActionState, useState, useSyncExternalStore, type FormEvent } from "react";

import type { Locale } from "@/i18n/config";
import { login, type LoginState } from "@/lib/auth-actions";

import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Label } from "./ui/label";

// "Remember me" keeps the EMAIL in this browser's storage (never the password: the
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
    password: string;
    showPassword: string;
    hidePassword: string;
    submit: string;
    signingIn: string;
    remember: string;
    rememberHint: string;
    errors: Record<NonNullable<LoginState["error"]>, string>;
  };
}) {
  const [state, action, pending] = useActionState(login, {});
  const [show, setShow] = useState(false);
  const next = useSearchParams().get("next") ?? "";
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

      {state.error && (
        <p role="alert" className="flex items-start gap-2 rounded-xl bg-danger-soft p-3 text-[15px] text-danger">
          <AlertCircle className="mt-0.5 size-5 shrink-0" aria-hidden />
          {labels.errors[state.error]}
        </p>
      )}

      <div className="space-y-2">
        <Label htmlFor="email" className="text-[15px]">
          {labels.email}
        </Label>
        <Input
          id="email"
          name="email"
          type="email"
          autoComplete="username"
          required
          defaultValue={state.email ?? remembered}
          className="h-12 rounded-xl bg-card/90 text-base shadow-[inset_0_1px_2px_rgb(15_23_42/6%)]"
        />
      </div>

      <div className="space-y-2">
        <Label htmlFor="password" className="text-[15px]">
          {labels.password}
        </Label>
        <div className="relative">
          <Input
            id="password"
            name="password"
            type={show ? "text" : "password"}
            autoComplete="current-password"
            required
            className="h-12 rounded-xl bg-card/90 pr-12 text-base shadow-[inset_0_1px_2px_rgb(15_23_42/6%)]"
          />
          <button suppressHydrationWarning
            type="button"
            onClick={() => setShow((s) => !s)}
            className="absolute top-1/2 right-2 grid size-9 -translate-y-1/2 place-items-center rounded-md text-muted-foreground hover:bg-muted"
            aria-label={show ? labels.hidePassword : labels.showPassword}
          >
            {show ? <EyeOff className="size-5" aria-hidden /> : <Eye className="size-5" aria-hidden />}
          </button>
        </div>
      </div>

      <label className="flex cursor-pointer items-start gap-3 select-none">
        <input suppressHydrationWarning
          type="checkbox"
          name="remember"
          defaultChecked={Boolean(remembered)}
          className="mt-0.5 size-[1.15rem] shrink-0 cursor-pointer rounded accent-[#1f3a5f]"
        />
        <span className="space-y-0.5">
          <span className="block text-[15px] font-semibold">{labels.remember}</span>
          <span className="block text-[13px] text-muted-foreground">{labels.rememberHint}</span>
        </span>
      </label>

      <Button type="submit" size="lg" className="mt-1 w-full" disabled={pending}>
        {pending ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <LogIn className="size-5" aria-hidden />}
        {pending ? labels.signingIn : labels.submit}
      </Button>
    </form>
  );
}
