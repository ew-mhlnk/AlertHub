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
  return (
    <>
      <PageHeader
        title="Молчание трекеров"
        description="Если трекер или датчик молчит дольше порога, приходит алерт. Чем выше уровень, тем позже и выше по цепочке."
        actions={
          canEdit && (
            <Button onClick={() => draft.setItems((items) => [...items, NEW_THRESHOLD])}>
              <PlusIcon /> Добавить порог
            </Button>
          )
        }
      />
      <ApiErrorView error={draft.loadError} />
      {draft.items === null && <Loading />}
      {draft.items !== null && (
        <Card className="overflow-hidden">
          <ThresholdsTable draft={draft} roles={roles} disabled={!canEdit} />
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

function ThresholdRow({ item, roles, disabled, onChange, onRemove }: RowProps) {
  const minutes = (value: string) => onChange({ silence_sec: Math.max(1, toSeconds(Number(value))) });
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
        <Input type="number" min={0} className="w-20" value={item.level} disabled={disabled} aria-label="Уровень"
          onChange={(event) => onChange({ level: Number(event.target.value) })} />
      </TableCell>
      <TableCell>
        <Input
          type="number"
          min={1}
          className="w-24"
          value={toMinutes(item.silence_sec)}
          disabled={disabled}
          aria-label="Тишина"
          onChange={(event) => minutes(event.target.value)}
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

const HEADERS = ["Что молчит", "Когда", "Уровень", "Тишина, мин", "Кому сообщать", ""];

interface TableProps {
  draft: DirectoryDraft<ThresholdRecord>;
  roles: Record<string, string>;
  disabled: boolean;
}

function ThresholdsTable({ draft, roles, disabled }: TableProps) {
  const items = draft.items ?? [];
  const update = (index: number, patch: Partial<ThresholdRecord>) =>
    draft.setItems((rows) => rows.map((row, position) => (position === index ? { ...row, ...patch } : row)));
  if (items.length === 0) {
    return <EmptyState icon={RadioTowerIcon} title="Порогов нет" />;
  }
  return (
    <Table>
      <TableHeader>
        <TableRow>
          {HEADERS.map((header) => (
            <TableHead key={header}>{header}</TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {items.map((item, index) => (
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
  );
}
