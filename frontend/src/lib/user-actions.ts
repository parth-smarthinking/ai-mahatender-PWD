"use server";

import { refresh } from "next/cache";

import { isLocale } from "@/i18n/config";

import { ApiError, apiFetch } from "./api";
import { getToken, requireUser, type Role } from "./auth";

export type CreateUserState = {
  ok?: boolean;
  error?: "duplicate" | "invalid" | "offline" | "forbidden";
  detail?: string;
  values?: { full_name: string; email: string; role: string; department_id: string }; // never the password
};

const ROLES: Role[] = ["admin", "tender_officer", "evaluator", "bidder"];

/** Admin creates a user. The backend validates again and writes the audit log entry. */
export async function createUser(_prev: CreateUserState, formData: FormData): Promise<CreateUserState> {
  const lang = String(formData.get("locale") ?? "en");
  // Re-check on the server: a hidden button is not security, this is.
  await requireUser(["admin"], isLocale(lang) ? lang : "en");

  const text = (key: string) => String(formData.get(key) ?? "");
  const values = { full_name: text("full_name"), email: text("email"), role: text("role"), department_id: text("department_id") };
  const role = String(formData.get("role")) as Role;
  if (!ROLES.includes(role)) return { error: "invalid", values };

  try {
    await apiFetch("/users", {
      method: "POST",
      token: await getToken(),
      json: {
        email: String(formData.get("email") ?? "").trim(),
        full_name: String(formData.get("full_name") ?? "").trim(),
        role,
        password: String(formData.get("password") ?? ""),
        // Department staff see only their department's tenders (backend rule).
        // Bidders belong to a company instead (linked in a later backend step).
        department_id: role === "bidder" ? null : String(formData.get("department_id") ?? "") || null,
      },
    });
  } catch (err) {
    if (err instanceof ApiError) {
      if (err.status === 409) return { error: "duplicate", values };
      if (err.status === 422) return { error: "invalid", detail: err.detail, values };
      if (err.status === 403) return { error: "forbidden", values };
    }
    return { error: "offline", values };
  }
  refresh(); // re-render the page so the new user appears in the list
  return { ok: true };
}

/** Admin activates or deactivates a user. */
export async function setUserActive(formData: FormData): Promise<void> {
  await changeUser(formData, { is_active: formData.get("active") === "true" });
}

/** Admin gives a user another role. */
export async function setUserRole(formData: FormData): Promise<void> {
  const role = String(formData.get("role")) as Role;
  if (ROLES.includes(role)) await changeUser(formData, { role });
}

async function changeUser(formData: FormData, json: { is_active?: boolean; role?: Role }): Promise<void> {
  const lang = String(formData.get("locale") ?? "en");
  await requireUser(["admin"], isLocale(lang) ? lang : "en");
  await apiFetch(`/users/${String(formData.get("id"))}`, { method: "PATCH", token: await getToken(), json });
  refresh();
}
