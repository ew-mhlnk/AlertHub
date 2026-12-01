// Таблица алертов: вся строка кликабельна, первая колонка — ссылка (можно открыть в новой вкладке).
import type { AlertSummary } from "../../api/alerts";
import { AlertStatusBadge, SeverityBadge } from "../../components/AlertBadges";
import { alertTypeTitle, formatTime } from "../../components/alertLabels";
import { Badge } from "../../components/ui/badge";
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
          <TableHead>Сработал</TableHead>
          <TableHead>Что случилось</TableHead>
          <TableHead>Важность</TableHead>
          <TableHead>Статус</TableHead>
          <TableHead>Рейс</TableHead>
          <TableHead>Трекер</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {items.map((alert) => (
          <TableRow key={alert.id} data-testid="alert-row" className="cursor-pointer" onClick={() => onOpen(alert.id)}>
            <TableCell className="whitespace-nowrap">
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
            <TableCell>
              <span className="font-medium">{alertTypeTitle(alert.type_code)}</span>
              <span className="ml-2 text-xs text-muted-foreground">{alert.type_code}</span>
            </TableCell>
            <TableCell>
              <SeverityBadge severity={alert.severity} />
            </TableCell>
            <TableCell className="space-x-1">
              <AlertStatusBadge status={alert.status} />
              {alert.late && <Badge variant="outline">данные опоздали</Badge>}
            </TableCell>
            <TableCell>{alert.tms_trip_id ?? "—"}</TableCell>
            <TableCell>{alert.unit_id ?? "—"}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
