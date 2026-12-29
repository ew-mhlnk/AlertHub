import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import type { AlertsApi, AlertSummary } from "../../api/alerts";
import { AlertsPage } from "./AlertsPage";

const ALERT = {
  id: "a1",
  type_code: "FR-1",
  category: "cargo",
  severity: "high",
  status: "notified",
  late: false,
  triggered_at: "2027-01-10T12:00:00Z",
} as AlertSummary;

describe("страница «Алерты»", () => {
  it("«Сбросить» очищает фильтры и адрес, вкладка остаётся", async () => {
    window.history.replaceState(null, "", "/alerts?tab=documents&tms_trip_id=418820");
    const listAlerts = vi.fn<AlertsApi["listAlerts"]>(() =>
      Promise.resolve({ kind: "ok", data: { items: [ALERT], next_cursor: null } }),
    );
    const onOpen = vi.fn();
    render(<AlertsPage api={{ listAlerts } as unknown as AlertsApi} onOpen={onOpen} />);
    fireEvent.click(screen.getByRole("button", { name: "Сбросить" }));
    expect(window.location.search).toBe("?tab=documents");
    expect(screen.getByLabelText("Рейс TMS")).toHaveValue("");
    expect(screen.queryByRole("button", { name: "Сбросить" })).not.toBeInTheDocument();
    await waitFor(() => expect(listAlerts.mock.lastCall?.[0]).toMatchObject({ tms_trip_id: "" }));

    // Название — ссылка: обычный щелчок открывает карточку, Ctrl+щелчок оставлен браузеру.
    const link = await screen.findByRole("link", { name: "Температура в камере вне диапазона" });
    expect(link).toHaveAttribute("href", "/alerts/a1");
    fireEvent.click(link, { ctrlKey: true });
    expect(onOpen).not.toHaveBeenCalled();
    fireEvent.click(link);
    expect(onOpen).toHaveBeenCalledExactlyOnceWith("a1");
  });

  it("щелчок по заголовку сортирует через API и попадает в адрес, «Найти» порядок не сбрасывает", async () => {
    window.history.replaceState(null, "", "/alerts");
    const listAlerts = vi.fn<AlertsApi["listAlerts"]>(() =>
      Promise.resolve({ kind: "ok", data: { items: [ALERT], next_cursor: null } }),
    );
    render(<AlertsPage api={{ listAlerts } as unknown as AlertsApi} onOpen={vi.fn()} />);
    const header = () => screen.getByRole("button", { name: "Важность" });
    fireEvent.click(header());
    expect(window.location.search).toBe("?sort=severity.desc");
    expect(listAlerts.mock.lastCall?.[0].sort).toEqual({ field: "severity", desc: true });
    expect(screen.getByRole("columnheader", { name: "Важность" })).toHaveAttribute("aria-sort", "descending");
    fireEvent.change(screen.getByLabelText("Заказ"), { target: { value: "77" } });
    fireEvent.click(screen.getByRole("button", { name: "Найти" }));
    await waitFor(() =>
      expect(listAlerts.mock.lastCall?.[0]).toMatchObject({ tms_order_id: "77", sort: { field: "severity" } }),
    );
    fireEvent.click(header());
    fireEvent.click(header());
    expect(window.location.search).toBe("?tms_order_id=77");
  });
});
