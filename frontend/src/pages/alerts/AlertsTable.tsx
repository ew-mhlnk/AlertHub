// Таблица алертов: вся строка кликабельна, первая колонка — ссылка (можно открыть в новой вкладке).
import type { AlertSummary } from "../../api/alerts";
import { AlertStatusBadge, SeverityBadge } from "../../components/AlertBadges";
import { alertTypeTitle, formatTime, SEVERITY_SWATCH } from "../../components/alertLabels";
import { Badge } from "../../components/ui/badge";
import { cn } from "../../lib/utils";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../../components/ui/table";

interface AlertsTableProps {
  items: AlertSummary[];
  onOpen: (alertId: string) => void;
}

export function AlertsTable({ items, onOpen }: AlertsTableProps) {
  if (items.length === 0) {
    return null;
  }
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead className="w-48">Сработал</TableHead>
          <TableHead className="w-full min-w-72">Что случилось</TableHead>
          <TableHead>Важность</TableHead>
          <TableHead>Статус</TableHead>
          <TableHead>Рейс</TableHead>
          <TableHead>Трекер</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {items.map((alert) => (
          <TableRow key={alert.id} data-testid="alert-row" className="cursor-pointer" onClick={() => onOpen(alert.id)}>
            <TableCell className="relative whitespace-nowrap">
              <span aria-hidden className={cn("absolute inset-y-0 left-0 w-1", SEVERITY_SWATCH[alert.severity])} />
              <a
                href={`/alerts/${alert.id}`}
                className="text-primary hover:underline"
                onClick={(event) => {
                  event.preventDefault();
                  event.stopPropagation();
                  onOpen(alert.id);
                }}
              >
                {formatTime(alert.triggered_at)}
              </a>
            </TableCell>
            <TableCell className="max-w-0 truncate" title={alertTypeTitle(alert.type_code)}>
              <span className="font-medium">{alertTypeTitle(alert.type_code)}</span>
              <span className="ml-2 text-xs text-muted-foreground">{alert.type_code}</span>
            </TableCell>
            <TableCell>
              <SeverityBadge severity={alert.severity} />
            </TableCell>
            <TableCell className="space-x-1 whitespace-nowrap">
              <AlertStatusBadge status={alert.status} />
              {alert.late && <Badge variant="outline">данные опоздали</Badge>}
            </TableCell>
            <TableCell className="whitespace-nowrap">{alert.tms_trip_id ?? "—"}</TableCell>
            <TableCell className="whitespace-nowrap">{alert.unit_id ?? "—"}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
