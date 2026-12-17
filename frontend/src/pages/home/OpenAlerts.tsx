// Блок обзора «Ждут реакции»: открытые алерты, сначала самые важные. Клик открывает карточку.
import { BellOffIcon } from "lucide-react";

import { AlertStatusBadge } from "../../components/AlertBadges";
import { alertTypeTitle, SEVERITY_LABELS, SEVERITY_SWATCH } from "../../components/alertLabels";
import { EmptyState, Loading } from "../../components/ListState";
import { Button } from "../../components/ui/button";
import { Card, CardHeader, CardTitle } from "../../components/ui/card";
import { cn } from "../../lib/utils";
import { ageLabel, byUrgency } from "./alertStrip";
import type { AlertScanState } from "./useAlertScan";

interface OpenAlertsProps {
  open: AlertScanState;
  now: number;
  onOpen: (alertId: string) => void;
  onOpenAll: () => void;
  limit?: number;
}

export function OpenAlerts({ open, now, onOpen, onOpenAll, limit = 7 }: OpenAlertsProps) {
  const items = byUrgency(open.items).slice(0, limit);
  const rest = open.items.length - items.length;
  return (
    <Card className="overflow-hidden">
      <CardHeader className="flex-row items-center justify-between py-4">
        <CardTitle>Ждут реакции</CardTitle>
        <Button variant="link" size="sm" className="h-auto p-0" onClick={onOpenAll}>
          Все алерты
        </Button>
      </CardHeader>
      {open.error !== null && <p className="px-5 py-4 text-sm text-destructive">{open.error}</p>}
      {open.loading && <Loading />}
      {!open.loading && open.error === null && items.length === 0 && (
        <EmptyState icon={BellOffIcon} title="Открытых алертов нет">
          Новые появятся здесь, как только сработают.
        </EmptyState>
      )}
      <ul className="divide-y">
        {items.map((alert) => (
          <li key={alert.id}>
            <button
              onClick={() => onOpen(alert.id)}
              className="relative grid w-full grid-cols-[6.5rem_1fr_auto_3.5rem] items-center gap-4 py-3 pr-5 pl-6 text-left outline-none hover:bg-muted/60 focus-visible:bg-muted"
            >
              <span aria-hidden className={cn("absolute inset-y-0 left-0 w-1", SEVERITY_SWATCH[alert.severity])} />
              <span className={cn("text-xs", alert.severity === "critical" ? "font-semibold" : "font-medium")}>
                {SEVERITY_LABELS[alert.severity] ?? alert.severity}
              </span>
              <span className="min-w-0">
                <span className="block truncate font-medium">{alertTypeTitle(alert.type_code)}</span>
                <span className="flex gap-3 text-xs text-muted-foreground">
                  {alert.tms_trip_id && <span>Рейс {alert.tms_trip_id}</span>}
                  {alert.unit_id && <span>Трекер {alert.unit_id}</span>}
                </span>
              </span>
              <AlertStatusBadge status={alert.status} />
              <span
                className="text-right text-xs text-muted-foreground"
                title={new Date(alert.triggered_at).toLocaleString("ru-RU")}
              >
                {ageLabel(alert.triggered_at, now)}
              </span>
            </button>
          </li>
        ))}
      </ul>
      {rest > 0 && (
        <button
          onClick={onOpenAll}
          className="w-full border-t px-6 py-2.5 text-left text-xs text-muted-foreground hover:bg-muted/60 hover:text-foreground"
        >
          Ещё {open.truncated ? `не меньше ${rest}` : rest} открытых в списке алертов
        </button>
      )}
    </Card>
  );
}
