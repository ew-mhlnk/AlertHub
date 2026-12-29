// «Сотрудники»: кто есть в системе, как с ним связаться, какие каналы он отключил и к каким мессенджерам привязан.
// Сами сотрудники приходят из кадровых систем, здесь настраивается только то, как Alert Hub до них достучится.
import { SearchIcon, Settings2Icon, UsersIcon } from "lucide-react";
import { useCallback, useState } from "react";

import type { AdminApi } from "../../api/admin";
import type { Employee, EmployeeSortField } from "../../api/console";
import { EmptyState, LoadMore } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { Input } from "../../components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../../components/ui/table";
import { SortHead } from "../../components/SortHead";
import type { Sorting } from "../../components/sorting";
import { usePagedList } from "../../components/usePagedList";
import { useUrlSort, useUrlState } from "../../components/useUrlState";
import { CHANNEL_LABELS } from "../settings/model";
import { EmployeeDialog, SYSTEM_LABELS } from "./EmployeeDialog";

const SORT_FIELDS: EmployeeSortField[] = ["full_name", "identities", "muted_channels"];

export function EmployeesPage({ api, canEdit }: { api: AdminApi; canEdit: boolean }) {
  const [query, setQuery] = useUrlState("q");
  const [search, setSearch] = useState(query);
  const sorting = useUrlSort(SORT_FIELDS);
  const { sort } = sorting;
  const [changed, setChanged] = useState<Map<string, Employee>>(new Map());
  const [open, setOpen] = useState<Employee | null>(null);
  const load = useCallback((cursor: string | null) => api.listEmployees({ query, cursor, sort }), [api, query, sort]);
  const list = usePagedList<Employee>(load);
  const items = list.items.map((employee) => changed.get(employee.id) ?? employee);
  const update = (employee: Employee) => {
    setChanged((current) => new Map(current).set(employee.id, employee));
    setOpen(employee);
  };
  return (
    <>
      <PageHeader
        title="Сотрудники"
        description="Список приходит из кадровых систем. Здесь настраивается, куда и как Alert Hub пишет каждому человеку."
      />
      <form
        className="mb-4 flex max-w-lg gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          setQuery(search.trim());
        }}
      >
        <Input
          placeholder="ФИО, почта или телефон"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <Button type="submit" variant="outline">
          <SearchIcon /> Найти
        </Button>
      </form>
      <Card className="overflow-hidden">
        {list.error !== null && (
          <p role="alert" className="p-4 text-sm text-destructive">
            {list.error}
          </p>
        )}
        {(list.loading || items.length > 0) && <EmployeesTable items={items} sorting={sorting} onOpen={setOpen} />}
        {!list.loading && list.error === null && items.length === 0 && (
          <EmptyState icon={UsersIcon} title="Никого не нашли" />
        )}
        <LoadMore loading={list.loading} hasMore={list.hasMore} onMore={list.loadMore} />
      </Card>
      {open !== null && (
        <EmployeeDialog api={api} employee={open} canEdit={canEdit} onChanged={update} onClose={() => setOpen(null)} />
      )}
    </>
  );
}

interface TableProps {
  items: Employee[];
  sorting: Sorting<EmployeeSortField>;
  onOpen: (employee: Employee) => void;
}

function EmployeesTable({ items, sorting, onOpen }: TableProps) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <SortHead field="full_name" sorting={sorting}>
            Сотрудник
          </SortHead>
          <SortHead field="identities" sorting={sorting} descFirst>
            Привязки
          </SortHead>
          <SortHead field="muted_channels" sorting={sorting} descFirst>
            Отключённые каналы
          </SortHead>
          <TableHead />
        </TableRow>
      </TableHeader>
      <TableBody>
        {items.map((employee) => (
          <TableRow key={employee.id} data-testid="employee-row" className={employee.active ? "" : "opacity-60"}>
            <TableCell>
              <div className="font-medium">{employee.full_name ?? "без имени"}</div>
              <div className="text-xs text-muted-foreground">
                {[employee.email, employee.phone].filter(Boolean).join(" · ") || "контактов нет"}
              </div>
            </TableCell>
            <TableCell>
              <div className="flex flex-wrap gap-1">
                {employee.identities.map((identity) => (
                  <Badge key={`${identity.system}:${identity.external_id}`} variant="outline">
                    {SYSTEM_LABELS[identity.system]}
                  </Badge>
                ))}
              </div>
            </TableCell>
            <TableCell>
              <div className="flex flex-wrap gap-1">
                {employee.muted_channels.length === 0 && <span className="text-muted-foreground">все включены</span>}
                {employee.muted_channels.map((channel) => (
                  <Badge key={channel} variant="warning">
                    {CHANNEL_LABELS[channel]}
                  </Badge>
                ))}
              </div>
            </TableCell>
            <TableCell className="text-right">
              <Button variant="ghost" size="sm" onClick={() => onOpen(employee)}>
                <Settings2Icon /> Настроить
              </Button>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
