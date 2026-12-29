// «Молчание трекеров»: через сколько минут тишины от трекера или датчика и кому сообщать (справочник liveness_thresholds).
import { PlusIcon, RadioTowerIcon, Trash2Icon } from "lucide-react";

import type { AdminApi } from "../../api/admin";
import { ApiErrorView } from "../../components/ApiErrorView";
import { EmptyState, Loading } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { Choice } from "../../components/ui/choice";
import { Input } from "../../components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../../components/ui/table";
import { SortHead } from "../../components/SortHead";
import { NothingFound, TableSearch } from "../../components/TableSearch";
import { useTableView, type TableView } from "../../components/useTableView";
import { toMinutes, toSeconds, type ThresholdRecord } from "./model";
import { SaveBar } from "./SaveBar";
import { useDirectoryDraft, type DirectoryDraft } from "./useDirectoryDraft";
import { useRoleTitles, withCurrent } from "./useRoleTitles";

const SUBJECTS: Record<"tracker" | "sensor", string> = {
  tracker: "Трекер",
  sensor: "Датчик",
};
const CONTEXTS: Record<ThresholdRecord["context"], string> = {
  in_trip: "В рейсе",
  off_trip: "Вне рейса",
};
const NEW_THRESHOLD: ThresholdRecord = {
  subject: "tracker",
  context: "in_trip",
  level: 1,
  silence_sec: 1800,
  role: "dispatcher",
};

export function ThresholdsPage({ api, canEdit }: { api: AdminApi; canEdit: boolean }) {
  const draft = useDirectoryDraft<ThresholdRecord>(api, "liveness_thresholds");
  const roles = useRoleTitles(api);
  const view = useThresholdsView(draft, roles);
  const add = () => {
    view.clear(); // иначе новая строка могла бы оказаться не видна
    draft.setItems((items) => [...items, NEW_THRESHOLD]);
  };
  return (
    <>
      <PageHeader
        title="Молчание трекеров"
        description="Если трекер или датчик молчит дольше порога, приходит алерт. Чем выше уровень, тем позже и выше по цепочке."
        actions={
          canEdit && (
            <Button onClick={add}>
              <PlusIcon /> Добавить порог
            </Button>
          )
        }
      />
      <ApiErrorView error={draft.loadError} />
      {draft.items === null && <Loading />}
      {draft.items !== null && (
        <Card className="overflow-hidden">
          <ThresholdsTable draft={draft} view={view} roles={roles} disabled={!canEdit} />
        </Card>
      )}
      <SaveBar dirty={draft.dirty} canEdit={canEdit} onSave={draft.save} onReset={draft.reset} />
    </>
  );
}

interface RowProps {
  item: ThresholdRecord;
  roles: Record<string, string>;
  disabled: boolean;
  onChange: (patch: Partial<ThresholdRecord>) => void;
  onRemove: () => void;
}

interface NumberFieldProps {
  label: string;
  min: number;
  value: number;
  disabled: boolean;
  onChange: (value: number) => void;
}

function NumberField({ label, onChange, ...props }: NumberFieldProps) {
  return (
    <Input
      type="number"
      className="w-24"
      aria-label={label}
      onChange={(event) => onChange(Number(event.target.value))}
      {...props}
    />
  );
}

function ThresholdRow({ item, roles, disabled, onChange, onRemove }: RowProps) {
  return (
    <TableRow data-testid="threshold-row">
      <TableCell>
        <Choice
          value={item.subject ?? "tracker"}
          labels={SUBJECTS}
          disabled={disabled}
          aria-label="Что молчит"
          onChange={(subject) => onChange({ subject })}
        />
      </TableCell>
      <TableCell>
        <Choice
          value={item.context}
          labels={CONTEXTS}
          disabled={disabled}
          aria-label="Когда"
          onChange={(context) => onChange({ context })}
        />
      </TableCell>
      <TableCell>
        <NumberField
          label="Уровень"
          min={0}
          value={item.level}
          disabled={disabled}
          onChange={(level) => onChange({ level })}
        />
      </TableCell>
      <TableCell>
        <NumberField
          label="Тишина"
          min={1}
          value={toMinutes(item.silence_sec)}
          disabled={disabled}
          onChange={(minutes) => onChange({ silence_sec: Math.max(1, toSeconds(minutes)) })}
        />
      </TableCell>
      <TableCell>
        <Choice
          value={item.role}
          labels={withCurrent(roles, item.role)}
          disabled={disabled}
          aria-label="Кому"
          onChange={(role) => onChange({ role })}
        />
      </TableCell>
      <TableCell className="text-right">
        {!disabled && (
          <Button variant="ghost" size="icon-sm" aria-label="Удалить" onClick={onRemove}>
            <Trash2Icon />
          </Button>
        )}
      </TableCell>
    </TableRow>
  );
}

const HEADERS = [
  { field: "subject", label: "Что молчит" },
  { field: "context", label: "Когда" },
  { field: "level", label: "Уровень" },
  { field: "silence", label: "Тишина, мин" },
  { field: "role", label: "Кому сообщать" },
] as const;

type ThresholdField = (typeof HEADERS)[number]["field"];

function useThresholdsView({ items, revision }: DirectoryDraft<ThresholdRecord>, roles: Record<string, string>) {
  const subject = (item: ThresholdRecord) => SUBJECTS[item.subject ?? "tracker"];
  const context = (item: ThresholdRecord) => CONTEXTS[item.context];
  const role = (item: ThresholdRecord) => roles[item.role] ?? item.role;
  return useTableView<ThresholdRecord, ThresholdField>(items ?? [], {
    columns: { subject, context, level: (item) => item.level, silence: (item) => item.silence_sec, role },
    search: (item) => [subject(item), context(item), role(item)].join(" "),
    heldBy: `${revision}:${items?.length}:${Object.keys(roles).length}`,
  });
}

interface TableProps {
  draft: DirectoryDraft<ThresholdRecord>;
  view: TableView<ThresholdRecord, ThresholdField>;
  roles: Record<string, string>;
  disabled: boolean;
}

function ThresholdsTable({ draft, view, roles, disabled }: TableProps) {
  const update = (index: number, patch: Partial<ThresholdRecord>) =>
    draft.setItems((rows) => rows.map((row, position) => (position === index ? { ...row, ...patch } : row)));
  if (draft.items?.length === 0) {
    return <EmptyState icon={RadioTowerIcon} title="Порогов нет" />;
  }
  return (
    <>
      <TableSearch placeholder="Что молчит, когда или кому" value={view.query} onChange={view.onQuery} />
      <Table>
        <TableHeader>
          <TableRow>
            {HEADERS.map(({ field, label }) => (
              <SortHead key={field} field={field} sorting={view}>
                {label}
              </SortHead>
            ))}
            <TableHead />
          </TableRow>
        </TableHeader>
        <TableBody>
          {view.rows.map(({ item, index }) => (
            <ThresholdRow
              key={index}
              item={item}
              roles={roles}
              disabled={disabled}
              onChange={(patch) => update(index, patch)}
              onRemove={() => draft.setItems((rows) => rows.filter((_, position) => position !== index))}
            />
          ))}
        </TableBody>
      </Table>
      {view.rows.length === 0 && <NothingFound />}
    </>
  );
}
