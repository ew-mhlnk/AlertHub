// Изменение ролей пользователя консоли с причиной. Последнего администратора снять нельзя: API ответит 409.
import { useState } from "react";

import type { AdminApi } from "../../api/admin";
import type { ApiFailure } from "../../api/http";
import type { ConsoleRole, ConsoleUser } from "../../api/console";
import { CONSOLE_ROLES, ROLE_LABELS } from "../../auth/roles";
import { ApiErrorView } from "../../components/ApiErrorView";
import { CheckboxList } from "../../components/CheckboxList";
import { Button } from "../../components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "../../components/ui/dialog";
import { FieldHint, Input, Label } from "../../components/ui/input";
import { toast } from "../../components/ui/sonner";

/** user = null — доступ выдаётся заранее, до первого входа человека. */
export type Editing = { user: ConsoleUser | null };

const OPTIONS = CONSOLE_ROLES.map((role) => ({ value: role, label: ROLE_LABELS[role] }));

interface RolesDialogProps {
  api: AdminApi;
  editing: Editing;
  onClose: () => void;
  onSaved: () => void;
}

export function RolesDialog({ api, editing, onClose, onSaved }: RolesDialogProps) {
  const { user } = editing;
  const [subject, setSubject] = useState(user?.subject ?? "");
  const [name, setName] = useState(user?.display_name ?? "");
  const [roles, setRoles] = useState<ConsoleRole[]>(user?.roles ?? ["viewer"]);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<ApiFailure | null>(null);
  const save = async () => {
    const response = await api.setConsoleUserRoles(subject.trim(), roles, reason.trim(), name.trim() || undefined);
    if (response.kind === "error") {
      setError(
        response.code === "last_admin"
          ? { ...response, message: "Нельзя снять роль с последнего администратора" }
          : response,
      );
      return;
    }
    toast.success(roles.length === 0 ? "Доступ закрыт" : "Роли сохранены");
    onSaved();
  };
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{user === null ? "Выдать доступ заранее" : (user.display_name ?? user.subject)}</DialogTitle>
        </DialogHeader>
        {user === null && <NewUserFields subject={subject} name={name} onSubject={setSubject} onName={setName} />}
        <CheckboxList options={OPTIONS} selected={roles} onChange={setRoles} columns={2} />
        <FieldHint>Без ролей человек сможет войти, но увидит экран «Нет доступа».</FieldHint>
        <Label>
          Причина
          <Input
            placeholder="Например, «перешёл в диспетчерскую»"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </Label>
        <ApiErrorView error={error} />
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Отмена
          </Button>
          <Button disabled={subject.trim() === "" || reason.trim().length < 3} onClick={() => void save()}>
            Сохранить
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

interface NewUserFieldsProps {
  subject: string;
  name: string;
  onSubject: (value: string) => void;
  onName: (value: string) => void;
}

function NewUserFields({ subject, name, onSubject, onName }: NewUserFieldsProps) {
  return (
    <>
      <Label>
        ID пользователя в SSO
        <Input value={subject} onChange={(event) => onSubject(event.target.value)} />
        <FieldHint>Обычно это логин или sub из корпоративного входа. Узнать его можно у администратора SSO.</FieldHint>
      </Label>
      <Label>
        Имя
        <Input value={name} onChange={(event) => onName(event.target.value)} />
      </Label>
    </>
  );
}
