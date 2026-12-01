// Страница «Алерты»: список от новых к старым с фильтрами по статусу, типу, рейсу и трекеру (ТЗ 7.1).
// Фильтры применяются кнопкой «Найти», следующая страница — кнопкой «Показать ещё» (курсор API).
import { BellOffIcon, SearchIcon } from "lucide-react";
import { useCallback, useState, type FormEvent } from "react";

import { EMPTY_FILTER, type AlertFilter, type AlertsApi, type AlertStatus } from "../../api/alerts";
import { ALERT_STATUS_LABELS, ALERT_TYPE_TITLES } from "../../components/alertLabels";
import { EmptyState, LoadMore } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { Input, Label, NativeSelect } from "../../components/ui/input";
import { usePagedList } from "../../components/usePagedList";
import { AlertsTable } from "./AlertsTable";

interface AlertsPageProps {
  api: AlertsApi;
  onOpen: (alertId: string) => void;
}

export function AlertsPage({ api, onOpen }: AlertsPageProps) {
  const [filter, setFilter] = useState<AlertFilter>(EMPTY_FILTER);
  const load = useCallback((cursor: string | null) => api.listAlerts(filter, cursor), [api, filter]);
  const list = usePagedList(load);

  return (
    <>
      <PageHeader title="Алерты" description="Все сработавшие алерты, новые сверху. Нажмите на строку, чтобы открыть карточку." />
      <Filters onApply={setFilter} />
      <Card className="overflow-hidden">
        {list.error !== null && (
          <p role="alert" className="px-5 py-4 text-sm text-destructive">
            {list.error}
          </p>
        )}
        <AlertsTable items={list.items} onOpen={onOpen} />
        {!list.loading && list.error === null && list.items.length === 0 && (
          <EmptyState icon={BellOffIcon} title="Алертов не найдено">
            Попробуйте изменить фильтры.
          </EmptyState>
        )}
        <LoadMore loading={list.loading} hasMore={list.hasMore} onMore={list.loadMore} />
      </Card>
    </>
  );
}

function Filters({ onApply }: { onApply: (filter: AlertFilter) => void }) {
  const [draft, setDraft] = useState<AlertFilter>(EMPTY_FILTER);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onApply(draft);
  };
  return (
    <form onSubmit={submit} aria-label="Фильтры" className="mb-4 flex flex-wrap items-end gap-3">
      <Label className="w-44">
        Статус
        <NativeSelect
          value={draft.status}
          onChange={(event) => setDraft({ ...draft, status: event.target.value as AlertStatus | "" })}
        >
          <option value="">Все</option>
          {Object.entries(ALERT_STATUS_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </NativeSelect>
      </Label>
      <Label className="w-64">
        Тип
        <NativeSelect value={draft.type_code} onChange={(event) => setDraft({ ...draft, type_code: event.target.value })}>
          <option value="">Все типы</option>
          {Object.entries(ALERT_TYPE_TITLES).map(([code, title]) => (
            <option key={code} value={code}>
              {title}
            </option>
          ))}
        </NativeSelect>
      </Label>
      <Label className="w-36">
        Рейс TMS
        <Input value={draft.tms_trip_id} onChange={(event) => setDraft({ ...draft, tms_trip_id: event.target.value })} />
      </Label>
      <Label className="w-36">
        Трекер
        <Input value={draft.unit_id} onChange={(event) => setDraft({ ...draft, unit_id: event.target.value })} />
      </Label>
      <Button type="submit">
        <SearchIcon /> Найти
      </Button>
    </form>
  );
}
