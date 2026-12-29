// Блок обзора «Горят сейчас»: открытые алерты по грузу, рейсу и связи, сначала самые важные, затем самые срочные. Клик открывает карточку.
import { BellOffIcon } from "lucide-react";
import type { ReactNode } from "react";

import type { AlertSummary } from "../../api/alerts";
import { AlertStatusBadge, SeverityBadge } from "../../components/AlertBadges";
import { AlertTitle } from "../../components/AlertTitle";
import { formatTime } from "../../components/alertLabels";
import { EmptyState, Loading } from "../../components/ListState";
import { Button } from "../../components/ui/button";
import { Card, CardHeader, CardTitle } from "../../components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../../components/ui/table";
import { SlaCountdown } from "../../components/SlaCountdown";
import { useNow } from "../../components/useNow";
import { ageLabel, byUrgency } from "./alertStrip";
import type { AlertScanState } from "./useAlertScan";

interface OpenAlertsProps {
  open: AlertScanState;
  onOpen: (alertId: string) => void;
  onOpenAll: () => void;
  /** Строка под таблицей: что открыто в других группах. */
  footer?: ReactNode;
  limit?: number;
}

export function OpenAlerts({ open, onOpen, onOpenAll, footer, limit = 8 }: OpenAlertsProps) {
  const items = byUrgency(open.items).slice(0, limit);
  const rest = open.items.length - items.length;
  return (
    <Card className="overflow-hidden">
      <CardHeader className="flex-row items-center justify-between">
        <CardTitle>Горят сейчас</CardTitle>
        <Button variant="link" size="sm" className="h-auto p-0" onClick={onOpenAll}>
          Все алерты
        </Button>
      </CardHeader>
      {open.error !== null && <p className="p-4 text-sm text-destructive">{open.error}</p>}
      {open.loading && <Loading />}
      {!open.loading && open.error === null && items.length === 0 && (
        <EmptyState icon={BellOffIcon} title="Сейчас ничего не горит">
          Новые появятся здесь, как только сработают.
        </EmptyState>
      )}
      {items.length > 0 && <OpenAlertsTable items={items} onOpen={onOpen} />}
      {rest > 0 && (
        <button
          onClick={onOpenAll}
          className="w-full border-t px-4 py-2.5 text-left text-xs text-muted-foreground hover:bg-muted hover:text-foreground"
        >
          Ещё {open.truncated ? `не меньше ${rest}` : rest} в списке «Горят сейчас»
        </button>
      )}
      {footer}
    </Card>
  );
}

function OpenAlertsTable({ items, onOpen }: Pick<OpenAlertsProps, "onOpen"> & { items: AlertSummary[] }) {
  const now = useNow(5000);
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Важность</TableHead>
          <TableHead className="w-full min-w-64">Что случилось</TableHead>
          <TableHead>Рейс</TableHead>
          <TableHead>Трекер</TableHead>
          <TableHead>Статус</TableHead>
          <TableHead>Срок ответа</TableHead>
          <TableHead className="text-right">Открыт</TableHead>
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
            <TableCell className="max-w-0">
              <AlertTitle alert={alert} onOpen={onOpen} />
            </TableCell>
            <TableCell className="whitespace-nowrap">{alert.tms_trip_id ?? "—"}</TableCell>
            <TableCell className="whitespace-nowrap">{alert.unit_id ?? "—"}</TableCell>
            <TableCell>
              <AlertStatusBadge status={alert.status} />
            </TableCell>
            <TableCell>
              {alert.response_deadline ? <SlaCountdown deadline={alert.response_deadline} now={now} /> : "—"}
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
