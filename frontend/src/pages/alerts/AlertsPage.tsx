// Страница «Алерты»: вкладки-срезы и список с фильтрами и сортировкой (ТЗ 7.1). Вкладка, фильтры и порядок — в адресе.
// Фильтры применяются кнопкой «Найти», следующая страница — кнопкой «Показать ещё» (курсор API).
// Раз в 30 с показанные строки читаются заново.
import { BellOffIcon } from "lucide-react";
import { useCallback, useMemo, useState } from "react";

import type { AlertsApi } from "../../api/alerts";
import { EmptyState, LoadMore } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { RefreshStatus } from "../../components/RefreshStatus";
import { useAutoRefresh } from "../../components/useAutoRefresh";
import { Card } from "../../components/ui/card";
import { Tabs, TabsList, TabsTrigger } from "../../components/ui/tabs";
import { usePagedList } from "../../components/usePagedList";
import { AlertFilters } from "./AlertFilters";
import { AlertsTable } from "./AlertsTable";
import { ALERT_TABS, filterFromView, searchFromView, viewFromSearch, type AlertsView } from "./alertTabs";

interface AlertsPageProps {
  api: AlertsApi;
  onOpen: (alertId: string) => void;
}

export function AlertsPage({ api, onOpen }: AlertsPageProps) {
  const [view, setView] = useState(() => viewFromSearch(window.location.search));
  const filter = useMemo(() => filterFromView(view), [view]);
  const load = useCallback((cursor: string | null) => api.listAlerts(filter, cursor), [api, filter]);
  const { startedAt, refresh } = useAutoRefresh();
  const list = usePagedList(load, startedAt);
  const apply = (next: AlertsView) => {
    window.history.replaceState(null, "", `/alerts${searchFromView(next)}`);
    setView(next);
  };
  // Рейс и трекер при смене вкладки остаются, а статус и тип — нет: на другой вкладке их может не быть.
  const openTab = (id: string) => {
    const tab = ALERT_TABS.find((item) => item.id === id);
    if (tab !== undefined) {
      apply({ ...view, tab, status: "", type_code: "" });
    }
  };

  return (
    <>
      <PageHeader
        title="Алерты"
        description={view.tab.hint}
        actions={<RefreshStatus loadedAt={list.loadedAt} stale={list.stale} onRefresh={refresh} />}
      />
      <Tabs value={view.tab.id} onValueChange={openTab} className="mb-4">
        <TabsList aria-label="Срезы алертов">
          {ALERT_TABS.map((tab) => (
            <TabsTrigger key={tab.id} value={tab.id}>
              {tab.label}
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>
      <AlertFilters key={view.tab.id} view={view} onApply={apply} />
      <Card className="overflow-hidden">
        {list.error !== null && (
          <p role="alert" className="p-4 text-sm text-destructive">
            {list.error}
          </p>
        )}
        {(list.loading || list.items.length > 0) && (
          <AlertsTable
            items={list.items}
            sorting={{ sort: view.sort, onSort: (sort) => apply({ ...view, sort }) }}
            onOpen={onOpen}
          />
        )}
        {!list.loading && list.error === null && list.items.length === 0 && (
          <EmptyState icon={BellOffIcon} title="Здесь алертов нет">
            Проверьте другие вкладки или измените фильтры.
          </EmptyState>
        )}
        <LoadMore loading={list.loading} hasMore={list.hasMore} onMore={list.loadMore} />
      </Card>
    </>
  );
}
