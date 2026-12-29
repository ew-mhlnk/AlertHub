import type { AlertSummary } from "../../api/alerts";
import { byManager } from "./orderRequests";

const NOW = Date.parse("2027-01-10T12:00:00Z");

function request(id: string, code: string, [order, manager]: (string | null)[], due: string): AlertSummary {
  return {
    id,
    type_code: code,
    tms_order_id: order,
    manager_name: manager,
    response_deadline: { level: 0, due_at: due, sla_sec: 1800 },
  } as AlertSummary;
}

describe("просьбы заполнить заказ по менеджерам", () => {
  it("собирает просьбы менеджера, заказ называет один раз, просроченных ставит выше", () => {
    const later = "2027-01-10T12:20:00Z";
    const rows = byManager(
      [
        request("1", "TECH-TRIP-TEMP", ["501", "Анна"], later),
        request("2", "TECH-TRIP-DATES", ["501", "Анна"], later),
        request("3", "TECH-TRIP-POINT", ["502", "Марина"], "2027-01-10T11:50:00Z"),
        request("4", "TECH-TRIP-DATES", [null, null], later),
      ],
      NOW,
    );
    expect(rows).toEqual([
      {
        manager: "Марина",
        missing: ["координаты точки"],
        orders: [{ label: "502", alertId: "3" }],
        total: 1,
        overdue: 1,
      },
      {
        manager: "Анна",
        missing: ["температура", "даты"],
        orders: [{ label: "501", alertId: "1" }],
        total: 2,
        overdue: 0,
      },
      { manager: null, missing: ["даты"], orders: [], total: 1, overdue: 0 },
    ]);
  });
});
