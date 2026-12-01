// Какой трекер PFT стоит на каком прицепе TMS: без этого алерт не знает госномер и рейс.
import { PlusIcon, Trash2Icon, TruckIcon } from "lucide-react";
import { useState } from "react";

import type { AdminApi } from "../../api/admin";
import { ApiErrorView } from "../../components/ApiErrorView";
import { EmptyState, Loading } from "../../components/ListState";
import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { Input } from "../../components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../../components/ui/table";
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

export function UnitMappingsTab({ api, canEdit }: { api: AdminApi; canEdit: boolean }) {
  const draft = useDirectoryDraft<UnitMapping>(api, "unit_mappings");
  const [filter, setFilter] = useState("");
  const change = (index: number, key: keyof UnitMapping, value: string) =>
    draft.setItems((items) =>
      items.map((item, position) =>
        position === index ? { ...item, [key]: key === "unit_id" || value.trim() !== "" ? value : null } : item,
      ),
    );
  const needle = filter.trim().toLowerCase();
  const visible = (draft.items ?? [])
    .map((item, index) => ({ item, index }))
    .filter(({ item }) => needle === "" || FIELDS.some(({ key }) => (item[key] ?? "").toLowerCase().includes(needle)));
  return (
    <>
      <div className="mb-3 flex gap-2">
        <Input
          placeholder="Найти по трекеру, номеру или прицепу"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        />
        {canEdit && (
          <Button variant="outline" onClick={() => draft.setItems((items) => [{ unit_id: "", plate: "" }, ...items])}>
            <PlusIcon /> Добавить
          </Button>
        )}
      </div>
      <ApiErrorView error={draft.loadError} />
      {draft.items === null && <Loading />}
      {draft.items !== null && (
        <Card className="overflow-hidden">
          {visible.length === 0 && <EmptyState icon={TruckIcon} title="Ничего не найдено" />}
          {visible.length > 0 && (
            <MappingsTable
              rows={visible.slice(0, 200)}
              canEdit={canEdit}
              onChange={change}
              onRemove={(index) => draft.setItems((items) => items.filter((_, position) => position !== index))}
            />
          )}
        </Card>
      )}
      <SaveBar dirty={draft.dirty} canEdit={canEdit} onSave={draft.save} onReset={draft.reset} />
    </>
  );
}

interface TableProps {
  rows: { item: UnitMapping; index: number }[];
  canEdit: boolean;
  onChange: (index: number, key: keyof UnitMapping, value: string) => void;
  onRemove: (index: number) => void;
}

function MappingsTable({ rows, canEdit, onChange, onRemove }: TableProps) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          {FIELDS.map(({ key, label }) => (
            <TableHead key={key}>{label}</TableHead>
          ))}
          <TableHead />
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map(({ item, index }) => (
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
