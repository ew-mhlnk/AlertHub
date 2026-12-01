// Окно «Новая подписка»: адрес https и события галочками.
import { PlusIcon } from "lucide-react";
import { useState, type FormEvent } from "react";

import type { AdminApi, WebhookCreated, WebhookEventType } from "../../api/admin";
import type { ApiFailure } from "../../api/http";
import { ApiErrorView } from "../../components/ApiErrorView";
import { CheckboxList } from "../../components/CheckboxList";
import { Button } from "../../components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "../../components/ui/dialog";
import { FieldHint, Input, Label } from "../../components/ui/input";

export const WEBHOOK_EVENTS: { value: WebhookEventType; label: string }[] = [
  { value: "alert.created", label: "Алерт создан" },
  { value: "alert.reacted", label: "Реакция на алерт" },
  { value: "alert.escalated", label: "Эскалация" },
  { value: "alert.resolved", label: "Алерт закрыт" },
  { value: "alert.auto_resolved", label: "Алерт закрылся сам" },
];

interface NewWebhookDialogProps {
  api: AdminApi;
  onCreated: (created: WebhookCreated) => void;
}

export function NewWebhookDialog({ api, onCreated }: NewWebhookDialogProps) {
  const [open, setOpen] = useState(false);
  const [url, setUrl] = useState("https://");
  const [events, setEvents] = useState<WebhookEventType[]>(["alert.created"]);
  const [error, setError] = useState<ApiFailure | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const response = await api.createWebhook({ url, events });
    if (response.kind === "error") {
      setError(response);
      return;
    }
    setError(null);
    setUrl("https://");
    setOpen(false);
    onCreated(response.data);
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button>
          <PlusIcon /> Новая подписка
        </Button>
      </DialogTrigger>
      <DialogContent>
        <form onSubmit={(event) => void submit(event)} aria-label="Новая подписка" className="grid gap-4">
          <DialogHeader>
            <DialogTitle>Новая подписка</DialogTitle>
            <DialogDescription>Секрет подписи покажем один раз сразу после создания.</DialogDescription>
          </DialogHeader>
          <Label>
            Адрес
            <Input value={url} onChange={(event) => setUrl(event.target.value)} className="font-mono" />
            <FieldHint>Только https.</FieldHint>
          </Label>
          <fieldset>
            <legend className="mb-2 text-sm font-medium">События</legend>
            <CheckboxList options={WEBHOOK_EVENTS} selected={events} onChange={setEvents} showCode />
          </fieldset>
          <ApiErrorView error={error} />
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setOpen(false)}>
              Отмена
            </Button>
            <Button type="submit" disabled={!url.startsWith("https://") || events.length === 0}>
              Создать подписку
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
