import "server-only";

import { apiFetch } from "./api";
import { getToken, type Role } from "./auth";

/** A user as the backend's /api/v1/users returns it. */
export interface ApiUser {
  id: string;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  department_id: string | null;
  created_at: string;
}

/** An office that a user can belong to. */
export interface Department {
  id: string;
  name: string;
  name_mr: string | null;
}

/** All offices (admins only). */
export async function listDepartments(): Promise<Department[]> {
  return apiFetch<Department[]>("/users/departments", { token: await getToken() });
}

/** All users (admins only; the backend answers 403 to anyone else). */
export async function listUsers(): Promise<ApiUser[]> {
  return apiFetch<ApiUser[]>("/users", { token: await getToken() });
}
