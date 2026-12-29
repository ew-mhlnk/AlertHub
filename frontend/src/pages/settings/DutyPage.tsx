// «Дежурные»: кто сейчас диспетчер, безопасность, техслужба и администратор и по какому графику
// (справочник role_assignments, FR-30). Водитель и менеджер рейса приходят из TMS, их здесь не назначают.
import { PencilIcon, PlusIcon, Trash2Icon, UserRoundCogIcon } from "lucide-react";
import { useState } from "react";

import type { AdminApi } from "../../api/admin";
import { ApiErrorView } from "../../components/ApiErrorView";
import { EmptyState, Loading } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../../components/ui/table";
import { SortHead } from "../../components/SortHead";
import { NothingFound, TableSearch } from "../../components/TableSearch";
import { useTableView } from "../../components/useTableView";
import { DutyDialog } from "./DutyDialog";
import { type RoleAssignmentRecord } from "./model";
import { SaveBar } from "./SaveBar";
import { describeSchedule } from "./schedule";
import { useDirectoryDraft } from "./useDirectoryDraft";
import { useEmployeeNames } from "./useEmployeeNames";
import { useRoleTitles } from "./useRoleTitles";

type Editing = { index: number | null; record: RoleAssignmentRecord };

export function DutyPage({ api, canEdit }: { api: AdminApi; canEdit: boolean }) {
  const duty = useDirectoryDraft<RoleAssignmentRecord>(api, "role_assignments");
  const names = useEmployeeNames(api, duty.items?.map((item) => item.employee_id) ?? []);
  const roles = useRoleTitles(api);
  const [editing, setEditing] = useState<Editing | null>(null);
  const apply = (record: RoleAssignmentRecord) => {
    duty.setItems((items) =>
      editing?.index == null
        ? [...items, record]
        : items.map((item, index) => (index === editing.index ? record : item)),
    );
    setEditing(null);
  };

  return (
    <>
      <PageHeader
        title="Дежурные"
        description="Конкретные люди и их график. Кто назначен здесь, тот получает алерты роли по графику, а не по должности. Водителя и менеджера рейса Alert Hub берёт из TMS."
        actions={
          canEdit && (
            <Button onClick={() => setEditing({ index: null, record: { role: "dispatcher", employee_id: "" } })}>
              <PlusIcon /> Назначить
            </Button>
          )
        }
      />
      <ApiErrorView error={duty.loadError} />
      {duty.items === null && <Loading />}
      {duty.items !== null && (
        <Card className="overflow-hidden">
          {duty.items.length === 0 && (
            <EmptyState icon={UserRoundCogIcon} title="Никто не назначен">
              Алерты получают все сотрудники с должностями из раздела «Роли».
            </EmptyState>
          )}
          <DutyTable
            items={duty.items}
            names={names}
            roles={roles}
            canEdit={canEdit}
            onEdit={(index) => setEditing({ index, record: duty.items?.[index] as RoleAssignmentRecord })}
            onRemove={(index) => duty.setItems((items) => items.filter((_, position) => position !== index))}
          />
        </Card>
      )}
      {editing !== null && (
        <DutyDialog api={api} roles={roles} record={editing.record} onClose={() => setEditing(null)} onApply={apply} />
      )}
      <SaveBar dirty={duty.dirty} canEdit={canEdit} onSave={duty.save} onReset={duty.reset} />
    </>
  );
}

interface TableProps {
  items: RoleAssignmentRecord[];
  names: Map<string, string>;
  roles: Record<string, string>;
  canEdit: boolean;
  onEdit: (index: number) => void;
  onRemove: (index: number) => void;
}

function DutyTable({ items, names, roles, canEdit, onEdit, onRemove }: TableProps) {
  const role = (item: RoleAssignmentRecord) => roles[item.role] ?? item.role;
  const employee = (item: RoleAssignmentRecord) => names.get(item.employee_id) ?? item.employee_id;
  const view = useTableView(items, {
    columns: { role, employee, schedule: describeSchedule, branch: (item) => item.branch },
    search: (item) => [role(item), employee(item), describeSchedule(item), item.branch].join(" "),
  });
  if (items.length === 0) {
    return null;
  }
  return (
    <>
      <TableSearch placeholder="Роль, сотрудник, график или филиал" value={view.query} onChange={view.onQuery} />
      <Table>
        <TableHeader>
          <TableRow>
            <SortHead field="role" sorting={view}>
              Роль
            </SortHead>
            <SortHead field="employee" sorting={view}>
              Сотрудник
            </SortHead>
            <SortHead field="schedule" sorting={view}>
              График
            </SortHead>
            <SortHead field="branch" sorting={view}>
              Филиал
            </SortHead>
            <TableHead />
          </TableRow>
        </TableHeader>
        <TableBody>
          {view.rows.map(({ item, index }) => (
            <TableRow key={`${item.role}:${item.employee_id}:${index}`} data-testid="duty-row">
              <TableCell>
                <Badge variant="default">{role(item)}</Badge>
              </TableCell>
              <TableCell className="font-medium">{employee(item)}</TableCell>
              <TableCell className="text-muted-foreground">{describeSchedule(item)}</TableCell>
              <TableCell>{item.branch ?? "—"}</TableCell>
              {canEdit && (
                <TableCell className="text-right whitespace-nowrap">
                  <Button variant="ghost" size="icon-sm" aria-label="Изменить" onClick={() => onEdit(index)}>
                    <PencilIcon />
                  </Button>
                  <Button variant="ghost" size="icon-sm" aria-label="Снять" onClick={() => onRemove(index)}>
                    <Trash2Icon />
                  </Button>
                </TableCell>
              )}
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {view.rows.length === 0 && <NothingFound />}
    </>
  );
}
