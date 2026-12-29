// «Типы алертов»: какие проверки включены, важность, задержки и как алерт закрывается (справочник alert_types, FR-11).
import { PencilIcon } from "lucide-react";
import { Fragment, useState } from "react";

import type { AdminApi } from "../../api/admin";
import { SeverityBadge } from "../../components/AlertBadges";
import { CATEGORY_LABELS, SEVERITY_LABELS, SEVERITY_ORDER } from "../../components/alertLabels";
import { CategoryIcon } from "../../components/CategoryIcon";
import { ApiErrorView } from "../../components/ApiErrorView";
import { Loading } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { Switch } from "../../components/ui/switch";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../../components/ui/table";
import { SortHead } from "../../components/SortHead";
import { NothingFound, TableSearch } from "../../components/TableSearch";
import { useTableView } from "../../components/useTableView";
import { AlertTypeDialog } from "./AlertTypeDialog";
import { formatDuration, groupTypes, type AlertTypeRecord } from "./model";
import { SaveBar } from "./SaveBar";
import { useDirectoryDraft } from "./useDirectoryDraft";

export function AlertTypesPage({ api, canEdit }: { api: AdminApi; canEdit: boolean }) {
  const types = useDirectoryDraft<AlertTypeRecord>(api, "alert_types");
  const [editing, setEditing] = useState<AlertTypeRecord | null>(null);
  const update = (next: AlertTypeRecord) =>
    types.setItems((items) => items.map((item) => (item.code === next.code ? next : item)));

  return (
    <>
      <PageHeader
        title="Типы алертов"
        description="Какие проверки работают, насколько они важны и когда алерт закрывается. Выключенный тип не создаёт новых алертов. Новый тип добавляется вместе с проверкой в коде сервиса."
      />
      <ApiErrorView error={types.loadError} />
      {types.items === null && <Loading />}
      {types.items !== null && (
        <TypesTable types={types.items} canEdit={canEdit} onUpdate={update} onEdit={setEditing} />
      )}
      {editing !== null && (
        <AlertTypeDialog
          type={editing}
          readOnly={!canEdit}
          onClose={() => setEditing(null)}
          onApply={(next) => {
            update(next);
            setEditing(null);
          }}
        />
      )}
      <SaveBar dirty={types.dirty} canEdit={canEdit} onSave={types.save} onReset={types.reset} />
    </>
  );
}

interface TypesTableProps {
  types: AlertTypeRecord[];
  canEdit: boolean;
  onUpdate: (type: AlertTypeRecord) => void;
  onEdit: (type: AlertTypeRecord) => void;
}

/** Сортировка действует внутри групп: сами группы остаются на своих местах. */
function TypesTable({ types, canEdit, onUpdate, onEdit }: TypesTableProps) {
  const view = useTableView(types, {
    columns: {
      active: (type) => (type.active === false ? 1 : 0),
      title: (type) => type.title,
      severity: (type) => SEVERITY_ORDER.indexOf(type.default_severity),
      delay: (type) => type.trigger_delay_sec ?? 0,
      closing: (type) => type.closing_policy,
    },
    search: (type) => [type.title, type.code, SEVERITY_LABELS[type.default_severity]].join(" "),
    // Переключатель в строке не должен её передвигать.
    heldBy: String(types.length),
  });
  return (
    <Card className="overflow-hidden">
      <TableSearch placeholder="Название, код или важность" value={view.query} onChange={view.onQuery} />
      <Table>
        <TableHeader>
          <TableRow>
            <SortHead field="active" sorting={view}>
              Включён
            </SortHead>
            <SortHead field="title" sorting={view}>
              Тип
            </SortHead>
            <SortHead field="severity" sorting={view} descFirst>
              Важность
            </SortHead>
            <SortHead field="delay" sorting={view}>
              Срабатывает через
            </SortHead>
            <SortHead field="closing" sorting={view}>
              Закрытие
            </SortHead>
            <TableHead />
          </TableRow>
        </TableHeader>
        <TableBody>
          {groupTypes(view.rows.map(({ item }) => item)).map(([category, items]) => (
            <Fragment key={category}>
              <TableRow className="bg-muted/50">
                <TableCell colSpan={6} className="h-10">
                  <span className="flex items-center gap-2 font-semibold">
                    <CategoryIcon category={category} decorative /> {CATEGORY_LABELS[category]}
                  </span>
                </TableCell>
              </TableRow>
              {items.map((type) => (
                <TypeRow key={type.code} type={type} canEdit={canEdit} onUpdate={onUpdate} onEdit={onEdit} />
              ))}
            </Fragment>
          ))}
        </TableBody>
      </Table>
      {view.rows.length === 0 && <NothingFound />}
    </Card>
  );
}

function TypeRow({ type, canEdit, onUpdate, onEdit }: Omit<TypesTableProps, "types"> & { type: AlertTypeRecord }) {
  return (
    <TableRow data-testid="alert-type-row">
      <TableCell>
        <Switch
          aria-label={`Включить ${type.title}`}
          checked={type.active !== false}
          disabled={!canEdit}
          onCheckedChange={(active) => onUpdate({ ...type, active })}
        />
      </TableCell>
      <TableCell>
        <span className="font-medium">{type.title}</span>
        <span className="block font-mono text-xs text-muted-foreground">{type.code}</span>
      </TableCell>
      <TableCell>
        <SeverityBadge severity={type.default_severity} />
      </TableCell>
      <TableCell>{formatDuration(type.trigger_delay_sec)}</TableCell>
      <TableCell className="space-x-1 whitespace-nowrap">
        <Badge variant="neutral">{type.closing_policy === "any" ? "хватит одного ответа" : "все обязательные"}</Badge>
        {type.auto_resolvable && <Badge variant="success">сам</Badge>}
      </TableCell>
      <TableCell className="text-right">
        <Button variant="ghost" size="sm" onClick={() => onEdit(type)}>
          <PencilIcon /> {canEdit ? "Изменить" : "Подробнее"}
        </Button>
      </TableCell>
    </TableRow>
  );
}
