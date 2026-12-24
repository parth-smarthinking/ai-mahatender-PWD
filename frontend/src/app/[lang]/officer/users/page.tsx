import { CircleCheck, CircleOff } from "lucide-react";

import { PageHeader } from "@/components/page-header";
import { Pill } from "@/components/status-badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { CreateUserForm, ToggleActiveButton } from "@/components/users-forms";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { requireUser } from "@/lib/auth";
import { fill, formatDate } from "@/lib/format";
import { listUsers } from "@/lib/users";

export async function generateMetadata() {
  return { title: (await getDictionary()).users.title };
}

/** Admin-only list of users, from the real backend (GET /api/v1/users). */
export default async function UsersPage() {
  const [dict, locale] = await Promise.all([getDictionary(), getLocale()]);
  const me = await requireUser(["admin"], locale); // officers who are not admins are sent home
  const users = await listUsers();
  const u = dict.users;

  return (
    <>
      <PageHeader title={u.title} description={u.subtitle} />
      <div className="grid gap-6 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <CardContent className="px-0">
            <ul className="divide-y">
              {users.map((user) => (
                <li key={user.id} className="flex flex-col gap-3 px-6 py-4">
                  <div className="min-w-0 flex-1">
                    <p className="font-semibold">
                      {user.full_name}
                      {user.id === me.id && <span className="ml-2 text-sm font-normal text-muted-foreground">({u.you})</span>}
                    </p>
                    <p className="truncate text-sm text-muted-foreground">{user.email}</p>
                    <p className="text-xs text-muted-foreground">
                      {fill(u.added, { date: formatDate(user.created_at.slice(0, 10), locale) })}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Pill tone="info" label={dict.roles[user.role]} />
                    {user.is_active ? (
                      <Pill tone="success" Icon={CircleCheck} label={u.active} />
                    ) : (
                      <Pill tone="neutral" Icon={CircleOff} label={u.inactive} />
                    )}
                    {user.id !== me.id && (
                      <ToggleActiveButton
                        id={user.id}
                        active={user.is_active}
                        locale={locale}
                        label={user.is_active ? u.deactivate : u.activate}
                      />
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>

        <Card className="h-fit lg:col-span-2">
          <CardHeader>
            <CardTitle>{u.add}</CardTitle>
          </CardHeader>
          <CardContent>
            <CreateUserForm
              locale={locale}
              // No "bidder": bidder sign-in is switched off (lib/auth-actions.ts)
              roles={(["tender_officer", "evaluator", "admin"] as const).map((value) => ({
                value,
                label: dict.roles[value],
              }))}
              labels={{
                fullName: u.fullName,
                email: u.email,
                role: u.role,
                password: u.password,
                create: u.create,
                created: u.created,
                errors: u.errors,
              }}
            />
          </CardContent>
        </Card>
      </div>
    </>
  );
}
