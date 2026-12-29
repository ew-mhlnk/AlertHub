// «Роли»: кому адресуются алерты и какие должности TMS входят в роль (справочник recipient_roles, D-16).
import { PencilIcon, PlusIcon, Trash2Icon } from "lucide-react";
import { useState } from "react";

import type { AdminApi } from "../../api/admin";
import type { Position } from "../../api/console";
import { ApiErrorView } from "../../components/ApiErrorView";
import { Loading } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../../components/ui/table";
import { SortHead } from "../../components/SortHead";
import { NothingFound, TableSearch } from "../../components/TableSearch";
import { useTableView } from "../../components/useTableView";
import { REQUIRED_ROLES, TRIP_ROLES, type RecipientRoleRecord } from "./model";
import { positionTitle, usePositions } from "./positions";
import { roleCode } from "./roleCode";
import { RoleDialog } from "./RoleDialog";
import { SaveBar } from "./SaveBar";
import { useDirectoryDraft } from "./useDirectoryDraft";

export function RolesPage({ api, canEdit }: { api: AdminApi; canEdit: boolean }) {
  const roles = useDirectoryDraft<RecipientRoleRecord>(api, "recipient_roles");
  const positions = usePositions(api);
  const [editing, setEditing] = useState<RecipientRoleRecord | null>(null);
  const apply = (role: RecipientRoleRecord) => {
    roles.setItems((items) =>
      role.code === ""
        ? [...items, { ...role, code: roleCode(role.title, items) }]
        : items.map((item) => (item.code === role.code ? role : item)),
    );
    setEditing(null);
  };
  return (
    <>
      <PageHeader
        title="Роли"
        description="Кому адресуются алерты. Сотрудник попадает в роль по должности в TMS. Если человека назначили в разделе «Дежурные», действует его график."
        actions={
          canEdit && (
            <Button onClick={() => setEditing({ code: "", title: "", position_codes: [] })}>
              <PlusIcon /> Добавить роль
            </Button>
          )
        }
      />
      <ApiErrorView error={roles.loadError} />
      {roles.items === null && roles.loadError === null && <Loading />}
      {roles.items !== null && (
        <Card className="overflow-hidden">
          <RolesTable
            items={roles.items}
            positions={positions}
            canEdit={canEdit}
            onEdit={setEditing}
            onRemove={(code) => roles.setItems((items) => items.filter((item) => item.code !== code))}
          />
        </Card>
      )}
      {editing !== null && (
        <RoleDialog role={editing} positions={positions} onClose={() => setEditing(null)} onApply={apply} />
      )}
      <SaveBar dirty={roles.dirty} canEdit={canEdit} onSave={roles.save} onReset={roles.reset} />
    </>
  );
}

interface TableProps {
  items: RecipientRoleRecord[];
  positions: Position[] | null;
  canEdit: boolean;
  onEdit: (role: RecipientRoleRecord) => void;
  onRemove: (code: string) => void;
}

function RolesTable({ items, positions, canEdit, onEdit, onRemove }: TableProps) {
  const view = useTableView(items, {
    columns: { title: (role) => role.title, positions: (role) => positionsText(role, positions) },
    search: (role) => [role.title, positionsText(role, positions)].join(" "),
  });
  return (
    <>
      <TableSearch placeholder="Роль или должность" value={view.query} onChange={view.onQuery} />
      <Table>
        <TableHeader>
          <TableRow>
            <SortHead field="title" sorting={view}>
              Роль
            </SortHead>
            <SortHead field="positions" sorting={view} className="w-full">
              Должности в TMS
            </SortHead>
            <TableHead />
          </TableRow>
        </TableHeader>
        <TableBody>
          {view.rows.map(({ item: role }) => (
            <RoleRow
              key={role.code}
              role={role}
              positions={positions}
              canEdit={canEdit}
              onEdit={onEdit}
              onRemove={onRemove}
            />
          ))}
        </TableBody>
      </Table>
      {view.rows.length === 0 && <NothingFound />}
    </>
  );
}

function positionsText(role: RecipientRoleRecord, positions: Position[] | null): string {
  if (TRIP_ROLES.includes(role.code)) {
    return "Из рейса или заказа";
  }
  return role.position_codes?.length
    ? role.position_codes.map((code) => positionTitle(positions, code)).join(", ")
    : "Только назначенные дежурные";
}

function RoleRow({
  role,
  positions,
  canEdit,
  onEdit,
  onRemove,
}: Omit<TableProps, "items"> & { role: RecipientRoleRecord }) {
  const text = positionsText(role, positions);
  return (
    <TableRow data-testid="role-row">
      <TableCell className="max-w-80 truncate font-medium" title={role.title}>
        {role.title}
      </TableCell>
      <TableCell className="max-w-0 truncate text-muted-foreground" title={text}>
        {text}
      </TableCell>
      <TableCell className="text-right whitespace-nowrap">
        {canEdit && (
          <>
            <Button variant="ghost" size="icon-sm" aria-label={`Изменить: ${role.title}`} onClick={() => onEdit(role)}>
              <PencilIcon />
            </Button>
            {!REQUIRED_ROLES.includes(role.code) && (
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label={`Удалить: ${role.title}`}
                onClick={() => onRemove(role.code)}
              >
                <Trash2Icon />
              </Button>
            )}
          </>
        )}
      </TableCell>
    </TableRow>
  );
}
