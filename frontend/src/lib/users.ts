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
  created_at: string;
}

/** All users (admins only; the backend answers 403 to anyone else). */
export async function listUsers(): Promise<ApiUser[]> {
  return apiFetch<ApiUser[]>("/users", { token: await getToken() });
}
