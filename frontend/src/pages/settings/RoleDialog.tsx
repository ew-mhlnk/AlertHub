// Окно роли: название и должности TMS.
import { useState } from "react";

import type { Position } from "../../api/console";
import { Button } from "../../components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "../../components/ui/dialog";
import { FieldHint, Input, Label } from "../../components/ui/input";
import { TRIP_ROLES, type RecipientRoleRecord } from "./model";
import { PositionPicker } from "./PositionPicker";

interface RoleDialogProps {
  role: RecipientRoleRecord;
  positions: Position[] | null;
  onClose: () => void;
  onApply: (role: RecipientRoleRecord) => void;
}

export function RoleDialog({ role, positions, onClose, onApply }: RoleDialogProps) {
  const [title, setTitle] = useState(role.title);
  const [codes, setCodes] = useState(role.position_codes ?? []);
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
          <div className="flex flex-col gap-1.5">
            <p className="text-sm leading-none font-medium">Должности в TMS</p>
            <PositionPicker positions={positions} selected={codes} onChange={setCodes} />
            <FieldHint>Все работающие сотрудники с этими должностями получат алерты роли.</FieldHint>
          </div>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Отмена
          </Button>
          <Button
            disabled={title.trim() === ""}
            onClick={() => onApply({ ...role, title: title.trim(), position_codes: codes })}
          >
            Применить
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
