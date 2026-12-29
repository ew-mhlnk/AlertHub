// Просьбы заполнить заказ, собранные по менеджерам. Только подсчёт для показа, без правил.
import type { AlertSummary } from "../../api/alerts";
import { alertTypeTitle } from "../../components/alertLabels";

/** Чего не хватает в заказе, одним словом: полное название типа в сводке не помещается. */
const MISSING: Record<string, string> = {
  "TECH-TRIP-TEMP": "температура",
  "TECH-TRIP-DATES": "даты",
  "TECH-TRIP-POINT": "координаты точки",
};

export interface ManagerRequests {
  /** null — менеджера среди получателей нет. */
  manager: string | null;
  missing: string[];
  /** По одной ссылке на заказ: ведёт на первую просьбу по нему. */
  orders: { label: string; alertId: string }[];
  total: number;
  overdue: number;
}

/** Сначала те, у кого больше просроченных просьб, затем у кого больше просьб; «без менеджера» — в общем порядке. */
export function byManager(alerts: AlertSummary[], now: number): ManagerRequests[] {
  const groups = new Map<string | null, AlertSummary[]>();
  for (const alert of alerts) {
    const manager = alert.manager_name ?? null;
    groups.set(manager, [...(groups.get(manager) ?? []), alert]);
  }
  return [...groups]
    .map(([manager, items]) => ({
      manager,
      missing: [...new Set(items.map((item) => MISSING[item.type_code] ?? alertTypeTitle(item.type_code)))],
      orders: ordersOf(items),
      total: items.length,
      overdue: items.filter((item) => item.response_deadline && Date.parse(item.response_deadline.due_at) <= now)
        .length,
    }))
    .sort(
      (left, right) =>
        right.overdue - left.overdue ||
        right.total - left.total ||
        (left.manager ?? "").localeCompare(right.manager ?? "", "ru"),
    );
}

function ordersOf(items: AlertSummary[]): ManagerRequests["orders"] {
  const orders = new Map<string, string>();
  for (const item of items) {
    const label = item.tms_order_id ?? (item.tms_trip_id ? `рейс ${item.tms_trip_id}` : null);
    if (label !== null && !orders.has(label)) {
      orders.set(label, item.id);
    }
  }
  return [...orders].map(([label, alertId]) => ({ label, alertId }));
}
