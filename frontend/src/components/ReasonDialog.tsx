// Окно подтверждения действия с обязательной причиной (она попадает в журнал аудита).
import { useState, type ReactNode } from "react";

import type { ApiFailure } from "../api/http";
import { ApiErrorView } from "./ApiErrorView";
import { Button } from "./ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "./ui/dialog";
import { Label, Textarea } from "./ui/input";

interface ReasonDialogProps {
  trigger: ReactNode;
  title: string;
  description: string;
  confirmLabel: string;
  destructive?: boolean;
  /** Возвращает ошибку или null, если всё прошло. */
  onConfirm: (reason: string) => Promise<ApiFailure | null>;
}

export function ReasonDialog({ trigger, title, description, confirmLabel, destructive, onConfirm }: ReasonDialogProps) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiFailure | null>(null);
  const confirm = async () => {
    setBusy(true);
    const failure = await onConfirm(reason.trim());
    setBusy(false);
    setError(failure);
    if (failure === null) {
      setOpen(false);
      setReason("");
    }
  };
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>{trigger}</DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{description}</DialogDescription>
        </DialogHeader>
        <Label>
          Причина
          <Textarea value={reason} onChange={(event) => setReason(event.target.value)} placeholder="Коротко: почему" />
        </Label>
        <ApiErrorView error={error} />
        <DialogFooter>
          <Button variant="outline" onClick={() => setOpen(false)}>
            Отмена
          </Button>
          <Button
            variant={destructive ? "destructive" : "default"}
            disabled={busy || reason.trim().length < 3}
            onClick={() => void confirm()}
          >
            {busy ? "Подождите…" : confirmLabel}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
