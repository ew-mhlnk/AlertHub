// Каналы, которыми сотрудник получает уведомления. Выключенный канал пропускается, сообщение уйдёт запасным.
import { useState } from "react";

import type { AdminApi } from "../../api/admin";
import type { Channel, Employee } from "../../api/console";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { toast } from "../../components/ui/sonner";
import { Switch } from "../../components/ui/switch";
import { CHANNEL_LABELS } from "../settings/model";

const PERSONAL: Channel[] = ["telegram", "viber", "truckoffice", "mail"];

export interface SectionProps {
  api: AdminApi;
  employee: Employee;
  canEdit: boolean;
  onChanged: (employee: Employee) => void;
}

export function ChannelsSection({ api, employee, canEdit, onChanged }: SectionProps) {
  const [muted, setMuted] = useState<Channel[]>(employee.muted_channels);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const dirty = [...muted].sort().join() !== [...employee.muted_channels].sort().join();
  const toggle = (channel: Channel, on: boolean) =>
    setMuted((current) => (on ? current.filter((item) => item !== channel) : [...current, channel]));
  const save = async () => {
    setBusy(true);
    const response = await api.setEmployeeNotifications(employee.id, muted, reason.trim());
    setBusy(false);
    if (response.kind === "error") {
      toast.error(response.message);
      return;
    }
    toast.success("Каналы сохранены");
    setReason("");
    onChanged(response.data);
  };
  return (
    <section className="grid gap-3">
      <h3 className="text-sm font-semibold">Каналы уведомлений</h3>
      <div className="grid grid-cols-2 gap-2">
        {PERSONAL.map((channel) => (
          <label key={channel} className="flex items-center justify-between rounded-md border px-3 py-2 text-sm">
            {CHANNEL_LABELS[channel]}
            <Switch
              checked={!muted.includes(channel)}
              disabled={!canEdit}
              aria-label={CHANNEL_LABELS[channel]}
              onCheckedChange={(on) => toggle(channel, on)}
            />
          </label>
        ))}
      </div>
      {canEdit && dirty && (
        <div className="flex gap-2">
          <Input
            placeholder="Причина, например «попросил не писать в Viber»"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
          <Button disabled={busy || reason.trim().length < 3} onClick={() => void save()}>
            Сохранить
          </Button>
        </div>
      )}
    </section>
  );
}
