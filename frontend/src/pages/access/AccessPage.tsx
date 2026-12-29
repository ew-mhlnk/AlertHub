// «Доступ к консоли»: кто может входить и что делать. Вход по SSO, роли выдаются здесь (решение владельца).
import { PencilIcon, ShieldIcon, UserPlusIcon } from "lucide-react";
import { useEffect, useState } from "react";

import type { AdminApi } from "../../api/admin";
import type { ApiFailure } from "../../api/http";
import type { ConsoleUser } from "../../api/console";
import { ROLE_LABELS } from "../../auth/roles";
import { ApiErrorView } from "../../components/ApiErrorView";
import { formatTime } from "../../components/alertLabels";
import { EmptyState, Loading } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../../components/ui/table";
import { SortHead } from "../../components/SortHead";
import { NothingFound, TableSearch } from "../../components/TableSearch";
import { useTableView } from "../../components/useTableView";
import { RolesDialog, type Editing } from "./RolesDialog";

export function AccessPage({ api, canEdit }: { api: AdminApi; canEdit: boolean }) {
  const [users, setUsers] = useState<ConsoleUser[] | null>(null);
  const [error, setError] = useState<ApiFailure | null>(null);
  const [editing, setEditing] = useState<Editing | null>(null);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    let cancelled = false;
    void api.listConsoleUsers().then((response) => {
      if (!cancelled) {
        setUsers(response.kind === "ok" ? response.data.items : []);
        setError(response.kind === "ok" ? null : response);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [api, version]);
  return (
    <>
      <PageHeader
        title="Доступ к консоли"
        description="Вход через корпоративный SSO. Человек появляется здесь после первого входа, роли выдаются и снимаются тут."
        actions={
          canEdit && (
            <Button variant="outline" onClick={() => setEditing({ user: null })}>
              <UserPlusIcon /> Выдать доступ заранее
            </Button>
          )
        }
      />
      <RolesHelp />
      <ApiErrorView error={error} />
      {users === null && <Loading />}
      {users !== null && (
        <Card className="overflow-hidden">
          {users.length === 0 && <EmptyState icon={ShieldIcon} title="Пока никто не входил" />}
          {users.length > 0 && <UsersTable users={users} canEdit={canEdit} onEdit={(user) => setEditing({ user })} />}
        </Card>
      )}
      {editing !== null && (
        <RolesDialog
          api={api}
          editing={editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            setVersion((value) => value + 1);
          }}
        />
      )}
    </>
  );
}

const ROLE_HELP: Record<keyof typeof ROLE_LABELS, string> = {
  viewer: "смотрит алерты",
  operator: "закрывает алерты, повторяет уведомления, разбирает очередь ошибок",
  admin: "настраивает всё: получателей, каналы, доступ, ключи API",
  auditor: "видит настройки и журналы, но ничего не меняет",
};

function RolesHelp() {
  return (
    <dl className="mb-4 grid gap-4 text-sm sm:grid-cols-2 xl:grid-cols-4">
      {Object.entries(ROLE_HELP).map(([role, help]) => (
        <div key={role} className="rounded-lg border bg-card px-4 py-3">
          <dt className="font-medium">{ROLE_LABELS[role as keyof typeof ROLE_LABELS]}</dt>
          <dd className="mt-0.5 text-muted-foreground">{help}</dd>
        </div>
      ))}
    </dl>
  );
}

function UsersTable({
  users,
  canEdit,
  onEdit,
}: {
  users: ConsoleUser[];
  canEdit: boolean;
  onEdit: (user: ConsoleUser) => void;
}) {
  const roles = (user: ConsoleUser) => user.roles.map((role) => ROLE_LABELS[role]).join(" ");
  const view = useTableView(users, {
    columns: {
      name: (user) => user.display_name ?? user.subject,
      roles,
      last_seen: (user) => user.last_seen_at,
    },
    search: (user) => [user.display_name, user.subject, roles(user) || "нет доступа"].join(" "),
  });
  return (
    <>
      <TableSearch placeholder="Имя, логин или роль" value={view.query} onChange={view.onQuery} />
      <Table>
        <TableHeader>
          <TableRow>
            <SortHead field="name" sorting={view}>
              Пользователь
            </SortHead>
            <SortHead field="roles" sorting={view}>
              Роли
            </SortHead>
            <SortHead field="last_seen" sorting={view} descFirst>
              Последний вход
            </SortHead>
            <TableHead />
          </TableRow>
        </TableHeader>
        <TableBody>
          {view.rows.map(({ item: user }) => (
            <UserRow key={user.subject} user={user} canEdit={canEdit} onEdit={onEdit} />
          ))}
        </TableBody>
      </Table>
      {view.rows.length === 0 && <NothingFound />}
    </>
  );
}

interface UserRowProps {
  user: ConsoleUser;
  canEdit: boolean;
  onEdit: (user: ConsoleUser) => void;
}

function UserRow({ user, canEdit, onEdit }: UserRowProps) {
  return (
    <TableRow data-testid="console-user-row">
      <TableCell>
        <div className="font-medium">{user.display_name ?? user.subject}</div>
        <code className="text-xs text-muted-foreground">{user.subject}</code>
      </TableCell>
      <TableCell>
        <div className="flex flex-wrap gap-1">
          {user.roles.length === 0 && <Badge variant="neutral">нет доступа</Badge>}
          {user.roles.map((role) => (
            <Badge key={role} variant={role === "admin" ? "default" : "outline"}>
              {ROLE_LABELS[role]}
            </Badge>
          ))}
        </div>
      </TableCell>
      <TableCell className="text-muted-foreground">
        {user.last_seen_at === null ? "ещё не входил" : formatTime(user.last_seen_at)}
      </TableCell>
      <TableCell className="text-right">
        {canEdit && (
          <Button variant="ghost" size="sm" onClick={() => onEdit(user)}>
            <PencilIcon /> Роли
          </Button>
        )}
      </TableCell>
    </TableRow>
  );
}
