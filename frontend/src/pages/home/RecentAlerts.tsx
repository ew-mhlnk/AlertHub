// Блок обзора «Последние алерты»: пять новых, клик открывает карточку.
import { BellOffIcon } from "lucide-react";
import { useCallback } from "react";

import type { AlertsApi } from "../../api/alerts";
import { EMPTY_FILTER } from "../../api/alerts";
import { AlertStatusBadge, SeverityBadge } from "../../components/AlertBadges";
import { alertTypeTitle, formatTime } from "../../components/alertLabels";
import { EmptyState, Loading } from "../../components/ListState";
import { Button } from "../../components/ui/button";
import { Card, CardHeader, CardTitle } from "../../components/ui/card";
import { usePagedList } from "../../components/usePagedList";

interface RecentAlertsProps {
  api: AlertsApi;
  onOpen: (alertId: string) => void;
  onOpenAll: () => void;
}

export function RecentAlerts({ api, onOpen, onOpenAll }: RecentAlertsProps) {
  const load = useCallback((cursor: string | null) => api.listAlerts(EMPTY_FILTER, cursor), [api]);
  const list = usePagedList(load);
  const items = list.items.slice(0, 5);
  return (
    <Card>
      <CardHeader className="flex-row items-center justify-between">
        <CardTitle>Последние алерты</CardTitle>
        <Button variant="link" size="sm" className="h-auto p-0" onClick={onOpenAll}>
          Все алерты
        </Button>
      </CardHeader>
      {list.error !== null && <p className="px-5 py-4 text-sm text-destructive">{list.error}</p>}
      {list.loading && <Loading />}
      {!list.loading && list.error === null && items.length === 0 && (
        <EmptyState icon={BellOffIcon} title="Алертов пока нет" />
      )}
      <ul className="divide-y">
        {items.map((alert) => (
          <li key={alert.id}>
            <button
              onClick={() => onOpen(alert.id)}
              className="flex w-full items-center gap-3 px-5 py-2.5 text-left hover:bg-muted/50"
            >
              <SeverityBadge severity={alert.severity} />
              <span className="flex-1 truncate font-medium">{alertTypeTitle(alert.type_code)}</span>
              <span className="text-xs text-muted-foreground">{alert.tms_trip_id ?? ""}</span>
              <AlertStatusBadge status={alert.status} />
              <span className="w-36 text-right text-xs text-muted-foreground">{formatTime(alert.triggered_at)}</span>
            </button>
          </li>
        ))}
      </ul>
    </Card>
  );
}
