// Таблица алертов: вся строка кликабельна, название — ссылка (можно открыть в новой вкладке).
import type { AlertSortField, AlertSummary } from "../../api/alerts";
import { AlertStatusBadge, SeverityBadge } from "../../components/AlertBadges";
import { AlertTitle } from "../../components/AlertTitle";
import { formatTime, SEVERITY_SWATCH } from "../../components/alertLabels";
import { Badge } from "../../components/ui/badge";
import { cn } from "../../lib/utils";
import { Table, TableBody, TableCell, TableHeader, TableRow } from "../../components/ui/table";
import { SortHead } from "../../components/SortHead";
import type { Sorting } from "../../components/sorting";

interface AlertsTableProps {
  items: AlertSummary[];
  sorting: Sorting<AlertSortField>;
  onOpen: (alertId: string) => void;
}

export function AlertsTable({ items, sorting, onOpen }: AlertsTableProps) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <SortHead field="triggered_at" sorting={sorting} descFirst className="w-48">
            Сработал
          </SortHead>
          <SortHead field="title" sorting={sorting} className="w-full min-w-72">
            Что случилось
          </SortHead>
          <SortHead field="severity" sorting={sorting} descFirst>
            Важность
          </SortHead>
          <SortHead field="status" sorting={sorting}>
            Статус
          </SortHead>
          <SortHead field="tms_trip_id" sorting={sorting}>
            Рейс
          </SortHead>
          <SortHead field="tms_order_id" sorting={sorting}>
            Заказ
          </SortHead>
          <SortHead field="unit_id" sorting={sorting}>
            Трекер
          </SortHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {items.map((alert) => (
          <TableRow key={alert.id} data-testid="alert-row" className="cursor-pointer" onClick={() => onOpen(alert.id)}>
            <TableCell className="relative whitespace-nowrap">
              <span aria-hidden className={cn("absolute inset-y-0 left-0 w-1", SEVERITY_SWATCH[alert.severity])} />
              {formatTime(alert.triggered_at)}
            </TableCell>
            <TableCell className="max-w-0">
              <AlertTitle alert={alert} onOpen={onOpen} showCode />
            </TableCell>
            <TableCell>
              <SeverityBadge severity={alert.severity} />
            </TableCell>
            <TableCell className="space-x-1 whitespace-nowrap">
              <AlertStatusBadge status={alert.status} />
              {alert.late && <Badge variant="outline">данные опоздали</Badge>}
            </TableCell>
            <TableCell className="whitespace-nowrap">{alert.tms_trip_id ?? "—"}</TableCell>
            <TableCell className="whitespace-nowrap">{alert.tms_order_id ?? "—"}</TableCell>
            <TableCell className="whitespace-nowrap">{alert.unit_id ?? "—"}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
