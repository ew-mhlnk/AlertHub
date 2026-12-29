// Редактор графика: «всегда» или список смен (дни недели и часы) в выбранном часовом поясе.
import { PlusIcon, XIcon } from "lucide-react";

import { Button } from "../../components/ui/button";
import { Input, Label } from "../../components/ui/input";
import { Switch } from "../../components/ui/switch";
import { cn } from "../../lib/utils";
import type { DutyShift, RoleAssignmentRecord } from "./model";
import { DEFAULT_SHIFT, DEFAULT_TIMEZONE, WEEKDAYS } from "./schedule";

export type Schedule = NonNullable<RoleAssignmentRecord["duty_schedule"]>;

interface ScheduleEditorProps {
  value: Schedule | null;
  onChange: (value: Schedule | null) => void;
}

export function ScheduleEditor({ value, onChange }: ScheduleEditorProps) {
  return (
    <div className="grid gap-3 rounded-lg border p-4">
      <label className="flex items-center gap-3 text-sm font-medium">
        <Switch
          checked={value !== null}
          onCheckedChange={(on) => onChange(on ? { timezone: DEFAULT_TIMEZONE, shifts: [DEFAULT_SHIFT] } : null)}
        />
        Только по графику смен
      </label>
      {value === null && <p className="text-sm text-muted-foreground">Получает алерты в любое время.</p>}
      {value !== null && <ShiftsEditor value={value} onChange={onChange} addLabel="Ещё смена" newShift={DEFAULT_SHIFT} />}
    </div>
  );
}

interface ShiftsEditorProps {
  value: Schedule;
  addLabel: string;
  newShift: DutyShift;
  disabled?: boolean;
  onChange: (value: Schedule) => void;
}

/** Часовой пояс и строки «дни недели + часы». Общая часть графика дежурного и рабочих часов офиса. */
export function ShiftsEditor({ value, addLabel, newShift, disabled = false, onChange }: ShiftsEditorProps) {
  const setShifts = (shifts: DutyShift[]) => onChange({ ...value, shifts });
  return (
    <>
      <Label className="max-w-60">
        Часовой пояс
        <Input value={value.timezone} disabled={disabled} onChange={(event) => onChange({ ...value, timezone: event.target.value })} />
      </Label>
      {value.shifts.map((shift, index) => (
        <ShiftRow
          key={index}
          shift={shift}
          disabled={disabled}
          onChange={(next) => setShifts(value.shifts.map((item, at) => (at === index ? next : item)))}
          onRemove={value.shifts.length > 1 && !disabled ? () => setShifts(value.shifts.filter((_, at) => at !== index)) : null}
        />
      ))}
      {!disabled && (
        <Button variant="outline" size="sm" className="justify-self-start" onClick={() => setShifts([...value.shifts, newShift])}>
          <PlusIcon /> {addLabel}
        </Button>
      )}
    </>
  );
}

interface ShiftRowProps {
  shift: DutyShift;
  disabled: boolean;
  onChange: (shift: DutyShift) => void;
  onRemove: (() => void) | null;
}

function ShiftRow({ shift, disabled, onChange, onRemove }: ShiftRowProps) {
  const toggle = (day: number) =>
    onChange({ ...shift, weekdays: shift.weekdays.includes(day) ? shift.weekdays.filter((item) => item !== day) : [...shift.weekdays, day] });
  return (
    <div className="flex flex-wrap items-center gap-2">
      <div className="flex gap-1" role="group" aria-label="Дни недели">
        {WEEKDAYS.map((label, index) => (
          <button
            key={label}
            type="button"
            disabled={disabled}
            aria-pressed={shift.weekdays.includes(index + 1)}
            onClick={() => toggle(index + 1)}
            className={cn("h-8 w-9 rounded-md border text-xs", shift.weekdays.includes(index + 1) ? "border-primary bg-primary text-primary-foreground" : "hover:bg-muted")}
          >
            {label}
          </button>
        ))}
      </div>
      <Input type="time" aria-label="С" className="w-32" disabled={disabled} value={shift.from} onChange={(event) => onChange({ ...shift, from: event.target.value })} />
      <span className="text-muted-foreground">—</span>
      <Input type="time" aria-label="До" className="w-32" disabled={disabled} value={shift.to} onChange={(event) => onChange({ ...shift, to: event.target.value })} />
      {onRemove && (
        <Button variant="ghost" size="icon-sm" aria-label="Убрать смену" onClick={onRemove}>
          <XIcon />
        </Button>
      )}
    </div>
  );
}
