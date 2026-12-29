// Окно настройки типа алерта: название, важность, задержки, закрытие и параметры правила.
import { useState } from "react";

import type { AlertCategory } from "../../api/alerts";
import { CATEGORY_LABELS, CATEGORY_ORDER, defaultCategory } from "../../components/alertLabels";
import { Button } from "../../components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "../../components/ui/dialog";
import { Input, Label, NativeSelect } from "../../components/ui/input";
import { AlertTypeOptions } from "./AlertTypeOptions";
import { SEVERITY_OPTIONS, toMinutes, toSeconds, type AlertTypeRecord, type Severity } from "./model";

interface AlertTypeDialogProps {
  type: AlertTypeRecord;
  readOnly: boolean;
  onClose: () => void;
  onApply: (type: AlertTypeRecord) => void;
}

export function AlertTypeDialog({ type, readOnly, onClose, onApply }: AlertTypeDialogProps) {
  const [draft, setDraft] = useState(type);
  const set = (patch: Partial<AlertTypeRecord>) => setDraft((current) => ({ ...current, ...patch }));
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{type.title}</DialogTitle>
          <DialogDescription className="font-mono">{type.code}</DialogDescription>
        </DialogHeader>
        <fieldset disabled={readOnly} className="grid gap-4 sm:grid-cols-2">
          <Label className="sm:col-span-2">
            Название
            <Input value={draft.title} onChange={(event) => set({ title: event.target.value })} />
          </Label>
          <CategoryField
            value={draft.category ?? defaultCategory(draft.code)}
            onChange={(category) => set({ category })}
          />
          <Label>
            Важность
            <NativeSelect
              value={draft.default_severity}
              onChange={(event) => set({ default_severity: event.target.value as Severity })}
            >
              {SEVERITY_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </NativeSelect>
          </Label>
          <Label>
            Срабатывать, если нарушение длится, минут
            <Input
              type="number"
              min={0}
              value={toMinutes(draft.trigger_delay_sec)}
              onChange={(event) => set({ trigger_delay_sec: toSeconds(Number(event.target.value)) })}
            />
          </Label>
          <AlertTypeOptions draft={draft} set={set} />
        </fieldset>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {readOnly ? "Закрыть" : "Отмена"}
          </Button>
          {!readOnly && <Button onClick={() => onApply(draft)}>Применить</Button>}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** Группа решает, на какой вкладке «Алертов» виден тип. */
function CategoryField({ value, onChange }: { value: AlertCategory; onChange: (value: AlertCategory) => void }) {
  return (
    <Label className="sm:col-span-2">
      Группа
      <NativeSelect value={value} onChange={(event) => onChange(event.target.value as AlertCategory)}>
        {CATEGORY_ORDER.map((category) => (
          <option key={category} value={category}>
            {CATEGORY_LABELS[category]}
          </option>
        ))}
      </NativeSelect>
    </Label>
  );
}
