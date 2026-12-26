import { RegisterTitle } from "@/components/register";
import { CreateUserForm, RoleSelect, ToggleActiveButton } from "@/components/users-forms";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { requireUser } from "@/lib/auth";
import { listDepartments, listUsers } from "@/lib/users";

import "@/components/users.css";

export async function generateMetadata() {
  return { title: (await getDictionary()).users.title };
}

const ROLES = ["tender_officer", "evaluator", "admin"] as const; // no "bidder": bidder sign-in is switched off (lib/auth-actions.ts)

/** Admin-only list of users, from the real backend (GET /api/v1/users). */
export default async function UsersPage() {
  const [dict, locale] = await Promise.all([getDictionary(), getLocale()]);
  const me = await requireUser(["admin"], locale); // officers who are not admins are sent home
  const [users, offices] = await Promise.all([listUsers(), listDepartments()]);
  const u = dict.users;
  const officeName = (o: (typeof offices)[number]) => (locale === "mr" && o.name_mr) || o.name;
  const departments = offices.map((o) => ({ value: o.id, label: officeName(o) }));
  const roles = ROLES.map((value) => ({ value, label: dict.roles[value] }));

  return (
    <div className="us-page">
      <RegisterTitle title={u.title} text={u.subtitle} />
      <div className="us-columns">
        <div className="rg-section us-list">
          <div className="overflow-x-auto" tabIndex={0} role="region" aria-label={u.title}>
            <table className="rg-table">
              <thead>
                <tr>
                  <th scope="col" className="w-[22%]">{u.name}</th>
                  <th scope="col" className="w-[28%]">{u.email}</th>
                  <th scope="col" className="w-[16%]">{u.role}</th>
                  <th scope="col" className="w-[16%]">{u.department}</th>
                  <th scope="col" className="w-[9%]">{u.status}</th>
                  <th scope="col" className="w-[9%]">{u.action}</th>
                </tr>
              </thead>
              <tbody>
                {users.map((user) => (
                  <tr key={user.id}>
                    <td>
                      <b>{user.full_name}</b>
                      {/* The post held ("Executive Engineer") is not stored yet */}
                      {user.role !== "admin" && <div className="text-[0.75rem] text-muted-foreground">{u.noDesignation}</div>}
                    </td>
                    <td>{user.email}</td>
                    <td>
                      {/* Without an office only an administrator can work, so their role stays */}
                      {user.id === me.id || user.role === "bidder" || !user.department_id ? (
                        dict.roles[user.role]
                      ) : (
                        <RoleSelect id={user.id} name={user.full_name} role={user.role} roles={roles} locale={locale} labels={u} />
                      )}
                    </td>
                    <td>{user.role === "admin" ? u.all : (departments.find((o) => o.value === user.department_id)?.label ?? "–")}</td>
                    <td className={user.is_active ? "font-semibold text-success" : "font-semibold text-muted-foreground"}>{user.is_active ? u.active : u.inactive}</td>
                    <td>
                      {user.id === me.id ? (
                        "—"
                      ) : (
                        <ToggleActiveButton id={user.id} name={user.full_name} active={user.is_active} locale={locale} label={user.is_active ? u.deactivate : u.activate} />
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
        <CreateUserForm
          locale={locale}
          roles={roles.map((r) => (r.value === "evaluator" ? { ...r, label: u.evaluatorOption } : r))}
          departments={departments}
          labels={u}
        />
      </div>
      <p className="text-[0.75rem] text-muted-foreground">{u.foot}</p>
    </div>
  );
}
