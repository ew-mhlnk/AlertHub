// Окно роли: название и коды должностей TMS.
import { useState } from "react";

import { Button } from "../../components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "../../components/ui/dialog";
import { FieldHint, Input, Label } from "../../components/ui/input";
import { TRIP_ROLES, type RecipientRoleRecord } from "./model";
import { parsePositions } from "./roleCode";

interface RoleDialogProps {
  role: RecipientRoleRecord;
  onClose: () => void;
  onApply: (role: RecipientRoleRecord) => void;
}

export function RoleDialog({ role, onClose, onApply }: RoleDialogProps) {
  const [title, setTitle] = useState(role.title);
  const [positions, setPositions] = useState((role.position_codes ?? []).join(", "));
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{role.code === "" ? "Новая роль" : "Роль"}</DialogTitle>
        </DialogHeader>
        <Label>
          Название
          <Input value={title} maxLength={100} onChange={(event) => setTitle(event.target.value)} />
        </Label>
        {!TRIP_ROLES.includes(role.code) && (
          <Label>
            Коды должностей в TMS
            <Input value={positions} placeholder="0, 7, 29" onChange={(event) => setPositions(event.target.value)} />
            <FieldHint>Через запятую. Все работающие сотрудники с этими должностями получат алерты роли.</FieldHint>
          </Label>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Отмена
          </Button>
          <Button
            disabled={title.trim() === ""}
            onClick={() => onApply({ ...role, title: title.trim(), position_codes: parsePositions(positions) })}
          >
            Применить
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
