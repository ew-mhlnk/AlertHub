// Плашка внизу экрана, когда есть несохранённые изменения: причина, «Сохранить» и «Отменить».
import { useState } from "react";

import type { ApiFailure } from "../../api/http";
import { ApiErrorView } from "../../components/ApiErrorView";
import { useUnsavedChanges } from "../../components/LeaveGuard";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { toast } from "../../components/ui/sonner";

interface SaveBarProps {
  dirty: boolean;
  canEdit: boolean;
  onSave: (reason: string) => Promise<ApiFailure | null>;
  onReset: () => void;
}

export function SaveBar({ dirty, canEdit, onSave, onReset }: SaveBarProps) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiFailure | null>(null);
  useUnsavedChanges(canEdit && dirty);
  if (!canEdit || (!dirty && error === null)) {
    return null;
  }
  const save = async () => {
    setBusy(true);
    const failure = await onSave(reason.trim());
    setBusy(false);
    setError(failure);
    if (failure === null) {
      setReason("");
      toast.success("Сохранено. Изменения действуют для новых алертов.");
    }
  };
  return (
    <div className="sticky bottom-0 z-10 -mx-6 mt-6 border-t bg-background/95 px-6 py-3 backdrop-blur">
      <ApiErrorView error={error} />
      <div className="flex flex-wrap items-center gap-2">
        <span className="mr-auto text-sm font-medium">Есть несохранённые изменения</span>
        <Input
          aria-label="Причина изменения"
          placeholder="Что и зачем меняете (попадёт в историю)"
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          className="w-80"
        />
        <Button
          variant="outline"
          onClick={() => {
            setError(null);
            onReset();
          }}
        >
          {error?.code === "revision_conflict" ? "Загрузить свежую версию" : "Отменить"}
        </Button>
        <Button disabled={busy || reason.trim().length < 3} onClick={() => void save()}>
          {busy ? "Сохранение…" : "Сохранить"}
        </Button>
      </div>
    </div>
  );
}
