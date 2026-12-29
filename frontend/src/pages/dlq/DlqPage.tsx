// Разбор DLQ: сообщения, которые Alert Hub не смог обработать, повтор или выброс с причиной (AGENTS 4, п. 29).
// Что делать с каждым видом ошибки — docs/runbooks/dlq-growing.md. Каждое решение пишется в AuditLog.
import { InboxIcon } from "lucide-react";
import { useCallback, useState } from "react";

import type { AdminApi, DlqMessage, DlqSortField, DlqStatus } from "../../api/admin";
import { EmptyState, LoadMore } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { Card } from "../../components/ui/card";
import { Tabs, TabsList, TabsTrigger } from "../../components/ui/tabs";
import { toast } from "../../components/ui/sonner";
import { usePagedList } from "../../components/usePagedList";
import { useUrlSort } from "../../components/useUrlState";
import { DlqTable } from "./DlqTable";

export const DLQ_STATUS_LABELS: Record<DlqStatus, string> = {
  new: "Ждут разбора",
  replayed: "Повторены",
  discarded: "Выброшены",
};

const SORT_FIELDS: DlqSortField[] = ["received_at", "source", "error", "status"];

interface DlqPageProps {
  api: AdminApi;
  /** Повторять и выбрасывать может оператор; аудитор только смотрит. */
  canResolve: boolean;
}

export function DlqPage({ api, canResolve }: DlqPageProps) {
  const [status, setStatus] = useState<DlqStatus | "">("new");
  const sorting = useUrlSort(SORT_FIELDS);
  const { sort } = sorting;
  const [version, setVersion] = useState(0);
  // version в зависимостях: после решения список перечитывается с первой страницы.
  const load = useCallback((cursor: string | null) => api.listDlq(status, cursor, sort), [api, status, sort, version]); // eslint-disable-line react-hooks/exhaustive-deps
  const list = usePagedList<DlqMessage>(load);

  const resolve = async (message: DlqMessage, action: "replay" | "discard", reason: string) => {
    const response = await api.resolveDlq(message.id, action, reason);
    if (response.kind === "error") {
      return response;
    }
    toast.success(action === "replay" ? "Сообщение отправлено на повторную обработку" : "Сообщение выброшено");
    setVersion((value) => value + 1);
    return null;
  };

  return (
    <>
      <PageHeader
        title="Очередь ошибок"
        description="Сообщения от внешних систем, которые Alert Hub не смог обработать. Исправьте причину и повторите, или выбросите с пояснением."
      />
      <Tabs value={status} onValueChange={(value) => setStatus(value as DlqStatus | "")} className="mb-4">
        <TabsList>
          {Object.entries(DLQ_STATUS_LABELS).map(([value, label]) => (
            <TabsTrigger key={value} value={value}>
              {label}
            </TabsTrigger>
          ))}
          <TabsTrigger value="">Все</TabsTrigger>
        </TabsList>
      </Tabs>
      <Card className="overflow-hidden">
        {list.error !== null && (
          <p role="alert" className="px-5 py-4 text-sm text-destructive">
            {list.error}
          </p>
        )}
        {(list.loading || list.items.length > 0) && (
          <DlqTable items={list.items} sorting={sorting} canResolve={canResolve} onResolve={resolve} />
        )}
        {!list.loading && list.error === null && list.items.length === 0 && (
          <EmptyState icon={InboxIcon} title="Сообщений нет">
            Всё обработано.
          </EmptyState>
        )}
        <LoadMore loading={list.loading} hasMore={list.hasMore} onMore={list.loadMore} />
      </Card>
    </>
  );
}
