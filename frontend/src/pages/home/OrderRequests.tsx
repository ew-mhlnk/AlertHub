// Блок обзора «Заполнить в TMS»: у кого из менеджеров сколько просьб по заказам и чего в них не хватает.
import { Fragment } from "react";

import { Button } from "../../components/ui/button";
import { Card, CardHeader, CardTitle } from "../../components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../../components/ui/table";
import { byManager, type ManagerRequests } from "./orderRequests";
import type { AlertSummary } from "../../api/alerts";

const MAX_MANAGERS = 8;
const MAX_ORDERS = 3;

interface OrderRequestsProps {
  alerts: AlertSummary[];
  now: number;
  onOpen: (alertId: string) => void;
  onOpenAll: () => void;
}

/** Просьб нет — блока нет: обзор не занимает место пустой карточкой. */
export function OrderRequests({ alerts, now, onOpen, onOpenAll }: OrderRequestsProps) {
  if (alerts.length === 0) {
    return null;
  }
  const managers = byManager(alerts, now);
  const rest = managers.length - MAX_MANAGERS;
  return (
    <Card className="overflow-hidden" data-testid="order-requests">
      <CardHeader className="flex-row items-center justify-between">
        <CardTitle>
          Заполнить в TMS <span className="ml-1 font-normal text-muted-foreground">{alerts.length}</span>
        </CardTitle>
        <Button variant="link" size="sm" className="h-auto p-0" onClick={onOpenAll}>
          Весь список
        </Button>
      </CardHeader>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Менеджер</TableHead>
            <TableHead className="w-full min-w-48">Чего не хватает</TableHead>
            <TableHead>Заказы</TableHead>
            <TableHead className="text-right">Просьб</TableHead>
            <TableHead className="text-right">Просрочено</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {managers.slice(0, MAX_MANAGERS).map((row) => (
            <ManagerRow key={row.manager ?? ""} row={row} onOpen={onOpen} />
          ))}
        </TableBody>
      </Table>
      {rest > 0 && <p className="border-t px-4 py-2.5 text-xs text-muted-foreground">Ещё менеджеров: {rest}</p>}
    </Card>
  );
}

function ManagerRow({ row, onOpen }: { row: ManagerRequests; onOpen: (alertId: string) => void }) {
  const missing = row.missing.join(", ");
  const name = row.manager ?? "Менеджер не найден";
  return (
    <TableRow data-testid="manager-row">
      <TableCell className="max-w-64 truncate font-medium" title={name}>
        {name}
      </TableCell>
      <TableCell className="max-w-0 truncate" title={missing}>
        {missing}
      </TableCell>
      <TableCell className="whitespace-nowrap">
        {row.orders.length === 0 && "—"}
        {row.orders.slice(0, MAX_ORDERS).map((order, index) => (
          <Fragment key={order.label}>
            {index > 0 && ", "}
            <a
              href={`/alerts/${order.alertId}`}
              className="text-primary hover:underline"
              onClick={(event) => {
                event.preventDefault();
                onOpen(order.alertId);
              }}
            >
              {order.label}
            </a>
          </Fragment>
        ))}
        {row.orders.length > MAX_ORDERS && (
          <span className="text-muted-foreground"> и ещё {row.orders.length - MAX_ORDERS}</span>
        )}
      </TableCell>
      <TableCell className="text-right">{row.total}</TableCell>
      <TableCell className={row.overdue > 0 ? "text-right text-destructive" : "text-right text-muted-foreground"}>
        {row.overdue > 0 ? row.overdue : "—"}
      </TableCell>
    </TableRow>
  );
}
