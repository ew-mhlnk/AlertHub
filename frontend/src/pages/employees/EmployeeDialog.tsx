// Настройки одного сотрудника: какие каналы ему не нужны, ID в других системах и привязка Telegram по ссылке.
import type { AdminApi } from "../../api/admin";
import type { Employee, IdentitySystem } from "../../api/console";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "../../components/ui/dialog";
import { Separator } from "../../components/ui/skeleton";
import { ChannelsSection } from "./ChannelsSection";
import { IdentitiesSection } from "./IdentitiesSection";
import { TelegramLinkSection } from "./TelegramLinkSection";

export const SYSTEM_LABELS: Record<IdentitySystem, string> = {
  tms: "TMS",
  truckoffice: "TruckOffice",
  telegram: "Telegram",
  viber: "Viber",
  email: "Почта",
};

interface EmployeeDialogProps {
  api: AdminApi;
  employee: Employee;
  canEdit: boolean;
  onChanged: (employee: Employee) => void;
  onClose: () => void;
}

export function EmployeeDialog({ api, employee, canEdit, onChanged, onClose }: EmployeeDialogProps) {
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>{employee.full_name ?? "Сотрудник без имени"}</DialogTitle>
          <DialogDescription>
            {[employee.email, employee.phone].filter(Boolean).join(" · ") || "Контакты не указаны в кадровой системе"}
          </DialogDescription>
        </DialogHeader>
        <ChannelsSection api={api} employee={employee} canEdit={canEdit} onChanged={onChanged} />
        <Separator />
        <IdentitiesSection api={api} employee={employee} canEdit={canEdit} onChanged={onChanged} />
        {canEdit && (
          <>
            <Separator />
            <TelegramLinkSection api={api} employee={employee} />
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}
