// «Типы алертов»: какие проверки включены, важность, задержки и как алерт закрывается (справочник alert_types, FR-11).
import { PencilIcon } from "lucide-react";
import { useState } from "react";

import type { AdminApi } from "../../api/admin";
import { SeverityBadge } from "../../components/AlertBadges";
import { ApiErrorView } from "../../components/ApiErrorView";
import { Loading } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { Switch } from "../../components/ui/switch";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../../components/ui/table";
import { AlertTypeDialog } from "./AlertTypeDialog";
import { formatDuration, type AlertTypeRecord } from "./model";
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
        description="Какие проверки работают, насколько они важны и когда алерт закрывается. Выключенный тип не создаёт новых алертов."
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

function TypesTable({ types, canEdit, onUpdate, onEdit }: TypesTableProps) {
  return (
    <Card className="overflow-hidden">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Включён</TableHead>
            <TableHead>Тип</TableHead>
            <TableHead>Важность</TableHead>
            <TableHead>Срабатывает через</TableHead>
            <TableHead>Закрытие</TableHead>
            <TableHead />
          </TableRow>
        </TableHeader>
        <TableBody>
          {types.map((type) => (
            <TableRow key={type.code} data-testid="alert-type-row">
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
          ))}
        </TableBody>
      </Table>
    </Card>
  );
}
