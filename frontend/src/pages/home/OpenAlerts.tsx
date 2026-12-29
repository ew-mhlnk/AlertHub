// Блок обзора «Ждут реакции»: открытые алерты таблицей, сначала самые важные. Клик открывает карточку.
import { BellOffIcon } from "lucide-react";

import type { AlertSummary } from "../../api/alerts";
import { AlertStatusBadge, SeverityBadge } from "../../components/AlertBadges";
import { alertTypeTitle, formatTime } from "../../components/alertLabels";
import { EmptyState, Loading } from "../../components/ListState";
import { Button } from "../../components/ui/button";
import { Card, CardHeader, CardTitle } from "../../components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../../components/ui/table";
import { ageLabel, byUrgency } from "./alertStrip";
import type { AlertScanState } from "./useAlertScan";

interface OpenAlertsProps {
  open: AlertScanState;
  now: number;
  onOpen: (alertId: string) => void;
  onOpenAll: () => void;
  limit?: number;
}

export function OpenAlerts({ open, now, onOpen, onOpenAll, limit = 8 }: OpenAlertsProps) {
  const items = byUrgency(open.items).slice(0, limit);
  const rest = open.items.length - items.length;
  return (
    <Card className="overflow-hidden">
      <CardHeader className="flex-row items-center justify-between">
        <CardTitle>Ждут реакции</CardTitle>
        <Button variant="link" size="sm" className="h-auto p-0" onClick={onOpenAll}>
          Все алерты
        </Button>
      </CardHeader>
      {open.error !== null && <p className="p-4 text-sm text-destructive">{open.error}</p>}
      {open.loading && <Loading />}
      {!open.loading && open.error === null && items.length === 0 && (
        <EmptyState icon={BellOffIcon} title="Открытых алертов нет">
          Новые появятся здесь, как только сработают.
        </EmptyState>
      )}
      {items.length > 0 && (
        <OpenAlertsTable items={items} now={now} onOpen={onOpen} />
      )}
      {rest > 0 && (
        <button
          onClick={onOpenAll}
          className="w-full border-t px-4 py-2.5 text-left text-xs text-muted-foreground hover:bg-muted hover:text-foreground"
        >
          Ещё {open.truncated ? `не меньше ${rest}` : rest} открытых в списке алертов
        </button>
      )}
    </Card>
  );
}

function OpenAlertsTable({ items, now, onOpen }: Pick<OpenAlertsProps, "now" | "onOpen"> & { items: AlertSummary[] }) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Важность</TableHead>
          <TableHead className="w-full min-w-64">Что случилось</TableHead>
          <TableHead>Рейс</TableHead>
          <TableHead>Трекер</TableHead>
          <TableHead>Статус</TableHead>
          <TableHead className="text-right">Ждёт</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {items.map((alert) => (
          <TableRow
            key={alert.id}
            data-testid="open-alert-row"
            className="cursor-pointer"
            onClick={() => onOpen(alert.id)}
          >
            <TableCell>
              <SeverityBadge severity={alert.severity} />
            </TableCell>
            <TableCell className="max-w-0 truncate" title={alertTypeTitle(alert.type_code)}>
              <a
                href={`/alerts/${alert.id}`}
                className="font-medium hover:underline"
                onClick={(event) => {
                  event.preventDefault();
                  event.stopPropagation();
                  onOpen(alert.id);
                }}
              >
                {alertTypeTitle(alert.type_code)}
              </a>
            </TableCell>
            <TableCell className="whitespace-nowrap">{alert.tms_trip_id ?? "—"}</TableCell>
            <TableCell className="whitespace-nowrap">{alert.unit_id ?? "—"}</TableCell>
            <TableCell>
              <AlertStatusBadge status={alert.status} />
            </TableCell>
            <TableCell
              className="text-right whitespace-nowrap text-muted-foreground"
              title={formatTime(alert.triggered_at)}
            >
              {ageLabel(alert.triggered_at, now)}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
