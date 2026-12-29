// Карточка канала: подключён ли, доставки за сутки, последняя ошибка и пробное сообщение выбранному сотруднику.
import { SendIcon } from "lucide-react";
import { useState } from "react";

import type { AdminApi } from "../../api/admin";
import type { ChannelStatus, TestResult } from "../../api/console";
import { formatTime } from "../../components/alertLabels";
import { EmployeePicker } from "../../components/EmployeePicker";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { toast } from "../../components/ui/sonner";
import { CHANNEL_LABELS } from "../settings/model";

interface ChannelCardProps {
  api: AdminApi;
  status: ChannelStatus;
  canTest: boolean;
}

export function ChannelCard({ api, status, canTest }: ChannelCardProps) {
  return (
    <Card data-testid="channel-card" className="flex flex-col">
      <CardHeader className="flex flex-row items-center justify-between">
        <CardTitle>{CHANNEL_LABELS[status.channel]}</CardTitle>
        <Badge variant={status.configured ? "success" : "neutral"}>
          {status.configured ? "Подключён" : "Не подключён"}
        </Badge>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col gap-3 text-sm">
        <div className="flex gap-6">
          <Stat label="Доставлено за сутки" value={status.delivered_24h} />
          <Stat label="Ошибок за сутки" value={status.failed_24h} danger={status.failed_24h > 0} />
        </div>
        {status.last_error !== null && (
          <p className="rounded-md bg-destructive/10 px-3 py-2 text-xs break-words text-destructive">
            {status.last_error_at !== null && `${formatTime(status.last_error_at)}: `}
            {status.last_error}
          </p>
        )}
        {canTest && status.configured && <TestSend api={api} status={status} />}
      </CardContent>
    </Card>
  );
}

function Stat({ label, value, danger = false }: { label: string; value: number; danger?: boolean }) {
  return (
    <div>
      <div className={danger ? "text-xl font-semibold text-destructive" : "text-xl font-semibold"}>{value}</div>
      <div className="text-xs text-muted-foreground">{label}</div>
    </div>
  );
}

function TestSend({ api, status }: { api: AdminApi; status: ChannelStatus }) {
  const [employeeId, setEmployeeId] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<TestResult | null>(null);
  const send = async () => {
    setBusy(true);
    const response = await api.sendTestNotification(status.channel, employeeId);
    setBusy(false);
    if (response.kind === "error") {
      toast.error(response.message);
      return;
    }
    setResult(response.data);
  };
  return (
    <div className="mt-auto grid gap-2 border-t pt-3">
      <span className="text-xs font-medium text-muted-foreground">Пробное сообщение</span>
      <div className="flex gap-2">
        <div className="flex-1">
          <EmployeePicker api={api} value={employeeId} onChange={setEmployeeId} placeholder="Кому отправить" />
        </div>
        <Button variant="outline" disabled={busy || employeeId === ""} onClick={() => void send()}>
          <SendIcon /> Отправить
        </Button>
      </div>
      {result !== null && (
        <Badge variant={result.delivered ? "success" : "danger"} className="w-fit whitespace-normal">
          {result.delivered ? "Доставлено" : `Не доставлено: ${result.error ?? "причина неизвестна"}`}
        </Badge>
      )}
    </div>
  );
}
