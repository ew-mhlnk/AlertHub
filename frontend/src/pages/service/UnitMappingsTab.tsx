// Какой трекер PFT стоит на каком прицепе TMS: без этого алерт не знает госномер и рейс.
import { PlusIcon, Trash2Icon, TruckIcon } from "lucide-react";

import type { AdminApi } from "../../api/admin";
import { ApiErrorView } from "../../components/ApiErrorView";
import { EmptyState, Loading } from "../../components/ListState";
import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { Input } from "../../components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../../components/ui/table";
import { SortHead } from "../../components/SortHead";
import { TableSearch } from "../../components/TableSearch";
import { useTableView, type TableView } from "../../components/useTableView";
import { SaveBar } from "../settings/SaveBar";
import { useDirectoryDraft } from "../settings/useDirectoryDraft";

interface UnitMapping {
  unit_id: string;
  plate?: string | null;
  tms_trailer_id?: string | null;
}

const FIELDS: { key: keyof UnitMapping; label: string }[] = [
  { key: "unit_id", label: "ID трекера в PFT" },
  { key: "plate", label: "Госномер" },
  { key: "tms_trailer_id", label: "ID прицепа в TMS" },
];

/** Больше полей ввода сразу страница рисует медленно. */
const MAX_ROWS = 200;

export function UnitMappingsTab({ api, canEdit }: { api: AdminApi; canEdit: boolean }) {
  const draft = useDirectoryDraft<UnitMapping>(api, "unit_mappings");
  const change = (index: number, key: keyof UnitMapping, value: string) =>
    draft.setItems((items) =>
      items.map((item, position) =>
        position === index ? { ...item, [key]: key === "unit_id" || value.trim() !== "" ? value : null } : item,
      ),
    );
  const items = draft.items ?? [];
  const view = useTableView<UnitMapping, keyof UnitMapping>(items, {
    columns: {
      unit_id: (item) => item.unit_id,
      plate: (item) => item.plate,
      tms_trailer_id: (item) => item.tms_trailer_id,
    },
    search: (item) => FIELDS.map(({ key }) => item[key] ?? "").join(" "),
    heldBy: `${draft.revision}:${items.length}`,
  });
  const add = () => {
    view.clear(); // иначе новая строка могла бы оказаться не видна
    draft.setItems((current) => [{ unit_id: "", plate: "" }, ...current]);
  };
  return (
    <>
      {canEdit && (
        <div className="mb-3 flex justify-end">
          <Button variant="outline" onClick={add}>
            <PlusIcon /> Добавить
          </Button>
        </div>
      )}
      <ApiErrorView error={draft.loadError} />
      {draft.items === null && <Loading />}
      {draft.items !== null && (
        <Card className="overflow-hidden">
          <TableSearch placeholder="Трекер, госномер или прицеп" value={view.query} onChange={view.onQuery} />
          {view.rows.length === 0 && <EmptyState icon={TruckIcon} title="Ничего не найдено" />}
          {view.rows.length > 0 && (
            <MappingsTable
              view={view}
              canEdit={canEdit}
              onChange={change}
              onRemove={(index) => draft.setItems((items) => items.filter((_, position) => position !== index))}
            />
          )}
          {view.rows.length > MAX_ROWS && (
            <p className="border-t px-4 py-2.5 text-xs text-muted-foreground">
              Показано {MAX_ROWS} из {view.rows.length}. Остальные найдутся поиском.
            </p>
          )}
        </Card>
      )}
      <SaveBar dirty={draft.dirty} canEdit={canEdit} onSave={draft.save} onReset={draft.reset} />
    </>
  );
}

interface TableProps {
  view: TableView<UnitMapping, keyof UnitMapping>;
  canEdit: boolean;
  onChange: (index: number, key: keyof UnitMapping, value: string) => void;
  onRemove: (index: number) => void;
}

function MappingsTable({ view, canEdit, onChange, onRemove }: TableProps) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          {FIELDS.map(({ key, label }) => (
            <SortHead key={key} field={key} sorting={view}>
              {label}
            </SortHead>
          ))}
          <TableHead />
        </TableRow>
      </TableHeader>
      <TableBody>
        {view.rows.slice(0, MAX_ROWS).map(({ item, index }) => (
          <TableRow key={index}>
            {FIELDS.map(({ key, label }) => (
              <TableCell key={key}>
                <Input
                  value={item[key] ?? ""}
                  disabled={!canEdit}
                  aria-label={label}
                  onChange={(event) => onChange(index, key, event.target.value)}
                />
              </TableCell>
            ))}
            <TableCell className="text-right">
              {canEdit && (
                <Button variant="ghost" size="icon-sm" aria-label="Удалить" onClick={() => onRemove(index)}>
                  <Trash2Icon />
                </Button>
              )}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
