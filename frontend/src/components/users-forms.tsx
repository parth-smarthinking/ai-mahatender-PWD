"use client";

import { AlertCircle, CircleCheck, Loader2, UserPlus } from "lucide-react";
import { useActionState, useEffect, useRef, useState } from "react";
import { useFormStatus } from "react-dom";

import type { Locale } from "@/i18n/config";
import type { Role } from "@/lib/auth";
import { createUser, setUserActive, type CreateUserState } from "@/lib/user-actions";

import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Label } from "./ui/label";

export function CreateUserForm({
  locale,
  roles,
  labels,
}: {
  locale: Locale;
  roles: { value: Role; label: string }[];
  labels: {
    fullName: string;
    email: string;
    role: string;
    password: string;
    create: string;
    created: string;
    errors: Record<NonNullable<CreateUserState["error"]>, string>;
  };
}) {
  const [state, action, pending] = useActionState(createUser, {});
  const [role, setRole] = useState<Role>("tender_officer");
  const form = useRef<HTMLFormElement>(null);

  // Clear the form after a successful create
  useEffect(() => {
    if (state.ok) form.current?.reset();
  }, [state]);

  return (
    <form ref={form} action={action} className="space-y-4">
      <input type="hidden" name="locale" value={locale} />
      <input type="hidden" name="role" value={role} />

      {state.error && (
        <p role="alert" className="flex items-start gap-2 rounded-xl bg-danger-soft p-3 text-sm text-danger">
          <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
          {labels.errors[state.error]}
        </p>
      )}
      {state.ok && (
        <p role="status" className="flex items-center gap-2 rounded-xl bg-success-soft p-3 text-sm text-success">
          <CircleCheck className="size-4" aria-hidden />
          {labels.created}
        </p>
      )}

      <Field id="full_name" label={labels.fullName}>
        <Input id="full_name" name="full_name" required minLength={2} defaultValue={state.values?.full_name} className="h-11" />
      </Field>
      <Field id="email" label={labels.email}>
        <Input id="email" name="email" type="email" required autoComplete="off" defaultValue={state.values?.email} className="h-11" />
      </Field>
      <fieldset className="space-y-2">
        <legend className="text-sm font-medium">{labels.role}</legend>
        <div className="grid grid-cols-2 gap-2">
          {roles.map((r) => (
            <button suppressHydrationWarning
              key={r.value}
              type="button"
              onClick={() => setRole(r.value)}
              aria-pressed={role === r.value}
              className={`rounded-lg border px-3 py-2 text-sm font-medium transition-colors ${
                role === r.value ? "border-primary bg-secondary text-primary" : "bg-card hover:bg-muted"
              }`}
            >
              {r.label}
            </button>
          ))}
        </div>
      </fieldset>
      <Field id="password" label={labels.password}>
        <Input id="password" name="password" type="password" required minLength={12} autoComplete="new-password" className="h-11" />
      </Field>

      <Button type="submit" size="lg" className="w-full" disabled={pending}>
        {pending ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <UserPlus className="size-5" aria-hidden />}
        {labels.create}
      </Button>
    </form>
  );
}

function Field({ id, label, children }: { id: string; label: string; children: React.ReactNode }) {
  return (
    <div className="space-y-2">
      <Label htmlFor={id}>{label}</Label>
      {children}
    </div>
  );
}

export function ToggleActiveButton({
  id,
  active,
  locale,
  label,
}: {
  id: string;
  active: boolean;
  locale: Locale;
  label: string;
}) {
  return (
    <form action={setUserActive}>
      <input type="hidden" name="id" value={id} />
      <input type="hidden" name="active" value={String(!active)} />
      <input type="hidden" name="locale" value={locale} />
      <SubmitButton label={label} destructive={active} />
    </form>
  );
}

/** useFormStatus tells a button inside a <form> whether that form is submitting. */
function SubmitButton({ label, destructive }: { label: string; destructive: boolean }) {
  const { pending } = useFormStatus();
  return (
    <Button type="submit" size="sm" variant={destructive ? "outline" : "default"} disabled={pending}>
      {pending && <Loader2 className="size-4 animate-spin" aria-hidden />}
      {label}
    </Button>
  );
}
