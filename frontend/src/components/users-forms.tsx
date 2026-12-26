"use client";

import { useActionState, useEffect, useRef } from "react";
import { useFormStatus } from "react-dom";

import type { Locale } from "@/i18n/config";
import type { Role } from "@/lib/auth";
import { fill } from "@/lib/format";
import { createUser, setUserActive, setUserRole, type CreateUserState } from "@/lib/user-actions";

import { useConfirm } from "./confirm-dialog";

export interface Choice<T extends string = string> {
  value: T;
  label: string;
}

export function CreateUserForm({
  locale,
  roles,
  departments,
  labels,
}: {
  locale: Locale;
  roles: Choice<Role>[];
  departments: Choice[];
  labels: {
    add: string;
    fullName: string;
    email: string;
    emailExample: string;
    role: string;
    department: string;
    password: string;
    passwordHint: string;
    create: string;
    created: string;
    errors: Record<NonNullable<CreateUserState["error"]>, string>;
  };
}) {
  const [state, action, pending] = useActionState(createUser, {});
  const form = useRef<HTMLFormElement>(null);

  // Clear the form after a successful create
  useEffect(() => {
    if (state.ok) form.current?.reset();
  }, [state]);

  return (
    <form ref={form} action={action} aria-labelledby="add-user" className="rg-section us-form">
      <h2 id="add-user">{labels.add}</h2>
      <input type="hidden" name="locale" value={locale} />
      <label className="rg-field" data-plain="true">
        {labels.fullName} *
        <input suppressHydrationWarning name="full_name" required minLength={2} defaultValue={state.values?.full_name} className="rg-input" />
      </label>
      <label className="rg-field" data-plain="true">
        {labels.email} *
        <input suppressHydrationWarning name="email" type="email" required autoComplete="off" placeholder={labels.emailExample} defaultValue={state.values?.email} className="rg-input" />
      </label>
      <label className="rg-field" data-plain="true">
        {labels.role} *
        <select suppressHydrationWarning key={`role-${state.values?.role}`} name="role" required defaultValue={state.values?.role} className="rg-input">
          {roles.map((r) => (
            <option key={r.value} value={r.value}>
              {r.label}
            </option>
          ))}
        </select>
      </label>
      <label className="rg-field" data-plain="true">
        {labels.department} *
        <select suppressHydrationWarning key={`office-${state.values?.department_id}`} name="department_id" required defaultValue={state.values?.department_id} className="rg-input">
          {departments.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
      </label>
      <label className="rg-field" data-plain="true">
        {labels.password} *
        <input suppressHydrationWarning name="password" type="password" required minLength={12} maxLength={128} autoComplete="new-password" className="rg-input" />
        <small>{labels.passwordHint}</small>
      </label>
      {state.error && (
        <p role="alert" className="rg-box rg-red">
          {labels.errors[state.error]}
        </p>
      )}
      {state.ok && (
        <p role="status" className="rg-box rg-green">
          {labels.created}
        </p>
      )}
      <button type="submit" disabled={pending} className="rg-btn h-10">
        {labels.create}
      </button>
    </form>
  );
}

/** The role in the list of users: choosing another one asks first, then saves it. */
export function RoleSelect({
  id,
  name,
  role,
  roles,
  locale,
  labels,
}: {
  id: string;
  name: string;
  role: Role;
  roles: Choice<Role>[];
  locale: Locale;
  labels: { roleOf: string; changeRole: string; changeRoleHint: string };
}) {
  const ask = useConfirm();
  const form = useRef<HTMLFormElement>(null);
  return (
    <form ref={form} action={setUserRole}>
      <input type="hidden" name="id" value={id} />
      <input type="hidden" name="locale" value={locale} />
      <select
        suppressHydrationWarning
        key={role}
        name="role"
        defaultValue={role}
        aria-label={fill(labels.roleOf, { name })}
        onChange={async (e) => {
          const box = e.currentTarget;
          const chosen = roles.find((r) => r.value === box.value)!;
          const yes = await ask({ title: labels.changeRole, message: fill(labels.changeRoleHint, { name, role: chosen.label }), action: labels.changeRole });
          if (yes) form.current?.requestSubmit();
          else box.value = role;
        }}
        className="us-role"
      >
        {roles.map((r) => (
          <option key={r.value} value={r.value}>
            {r.label}
          </option>
        ))}
      </select>
    </form>
  );
}

export function ToggleActiveButton({ id, name, active, locale, label }: { id: string; name: string; active: boolean; locale: Locale; label: string }) {
  return (
    <form action={setUserActive}>
      <input type="hidden" name="id" value={id} />
      <input type="hidden" name="active" value={String(!active)} />
      <input type="hidden" name="locale" value={locale} />
      <LinkButton label={label} about={name} />
    </form>
  );
}

/** useFormStatus tells a button inside a <form> whether that form is submitting. */
function LinkButton({ label, about }: { label: string; about: string }) {
  const { pending } = useFormStatus();
  return (
    <button type="submit" disabled={pending} aria-label={`${label}: ${about}`} className="rg-link cursor-pointer whitespace-nowrap disabled:opacity-55">
      {label}
    </button>
  );
}
