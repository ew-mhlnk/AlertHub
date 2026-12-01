// «Каналы»: подключены ли Telegram, Viber, TruckOffice и почта, сколько ушло за сутки и пробная отправка.
// Токены ботов и пароли почты живут в настройках сервера (NFR-9), поэтому здесь только состояние и проверка.
import { InfoIcon } from "lucide-react";
import { useEffect, useState } from "react";

import type { AdminApi } from "../../api/admin";
import type { ApiFailure } from "../../api/http";
import type { ChannelStatus } from "../../api/console";
import { ApiErrorView } from "../../components/ApiErrorView";
import { Loading } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { Alert, AlertDescription } from "../../components/ui/alert";
import { ChannelCard } from "./ChannelCard";

export function ChannelsPage({ api, canTest }: { api: AdminApi; canTest: boolean }) {
  const [items, setItems] = useState<ChannelStatus[] | null>(null);
  const [error, setError] = useState<ApiFailure | null>(null);
  useEffect(() => {
    let cancelled = false;
    void api.listChannels().then((response) => {
      if (cancelled) {
        return;
      }
      if (response.kind === "ok") {
        setItems(response.data.items);
      } else {
        setError(response);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [api]);
  return (
    <>
      <PageHeader
        title="Каналы"
        description="Куда Alert Hub умеет отправлять уведомления и как это работает прямо сейчас."
      />
      <Alert className="mb-4">
        <InfoIcon />
        <AlertDescription>
          Токены ботов и пароли почты хранятся в настройках сервера, а не в консоли: так их нельзя случайно подсмотреть.
          Чтобы подключить канал, их добавляет администратор сервера, после этого канал станет «Подключён».
        </AlertDescription>
      </Alert>
      <ApiErrorView error={error} />
      {items === null && error === null && <Loading />}
      <div className="grid gap-4 md:grid-cols-2">
        {items?.map((status) => (
          <ChannelCard key={status.channel} api={api} status={status} canTest={canTest} />
        ))}
      </div>
    </>
  );
}
