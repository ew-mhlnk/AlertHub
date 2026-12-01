// Окно назначения дежурного: роль, сотрудник из списка, график смен и срок действия.
import { useState } from "react";

import type { AdminApi } from "../../api/admin";
import { EmployeePicker } from "../../components/EmployeePicker";
import { Button } from "../../components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "../../components/ui/dialog";
import { FieldHint, Input, Label, NativeSelect } from "../../components/ui/input";
import { DUTY_ROLES, RECIPIENT_ROLE_LABELS, type DutyRole, type RoleAssignmentRecord } from "./model";
import { ScheduleEditor } from "./ScheduleEditor";

interface DutyDialogProps {
  api: AdminApi;
  record: RoleAssignmentRecord;
  onClose: () => void;
  onApply: (record: RoleAssignmentRecord) => void;
}

const toDate = (value: string | null | undefined) => (value ? value.slice(0, 10) : "");
const fromDate = (value: string, endOfDay: boolean) =>
  value === "" ? null : `${value}T${endOfDay ? "23:59:59" : "00:00:00"}Z`;

export function DutyDialog({ api, record, onClose, onApply }: DutyDialogProps) {
  const [draft, setDraft] = useState(record);
  const set = (patch: Partial<RoleAssignmentRecord>) => setDraft((current) => ({ ...current, ...patch }));
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Дежурный</DialogTitle>
        </DialogHeader>
        <div className="grid gap-4 sm:grid-cols-2">
          <Label>
            Роль
            <NativeSelect value={draft.role} onChange={(event) => set({ role: event.target.value as DutyRole })}>
              {DUTY_ROLES.map((role) => (
                <option key={role} value={role}>
                  {RECIPIENT_ROLE_LABELS[role]}
                </option>
              ))}
            </NativeSelect>
          </Label>
          <div className="flex flex-col gap-1.5">
            <span className="text-sm font-medium">Сотрудник</span>
            <EmployeePicker api={api} value={draft.employee_id} onChange={(employee_id) => set({ employee_id })} />
          </div>
          <Label>
            Действует с
            <Input type="date" value={toDate(draft.valid_from)} onChange={(event) => set({ valid_from: fromDate(event.target.value, false) })} />
          </Label>
          <Label>
            Действует по
            <Input type="date" value={toDate(draft.valid_to)} onChange={(event) => set({ valid_to: fromDate(event.target.value, true) })} />
          </Label>
          <Label className="sm:col-span-2">
            Филиал
            <Input value={draft.branch ?? ""} onChange={(event) => set({ branch: event.target.value || null })} />
            <FieldHint>Пока только для справки: у рейсов в TMS ещё нет филиала, поэтому алерты не фильтруются по нему.</FieldHint>
          </Label>
        </div>
        <ScheduleEditor value={draft.duty_schedule ?? null} onChange={(duty_schedule) => set({ duty_schedule })} />
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Отмена
          </Button>
          <Button disabled={draft.employee_id === ""} onClick={() => onApply(draft)}>
            Применить
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
