import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";

import type { AlertsApi, AlertSummary } from "../../api/alerts";
import type { HealthReady } from "../../api/client";
import type { ConsoleSession, ConsoleUser } from "../../auth/session";
import { HomePage } from "./HomePage";

function fakeSession(user: ConsoleUser | null): ConsoleSession & { signIn: ReturnType<typeof vi.fn> } {
  return {
    currentUser: () => Promise.resolve(user),
    signIn: vi.fn(() => Promise.resolve()),
    signOut: () => Promise.resolve(),
    completeSignIn: () => Promise.resolve(),
    accessToken: () => Promise.resolve(null),
  };
}

const degradedHealth: HealthReady = {
  status: "fail",
  checks: { database: "ok", broker: "fail", cache: "ok" },
};

describe("HomePage", () => {
  it("предлагает войти, если пользователь не вошёл", async () => {
    const session = fakeSession(null);
    render(<HomePage session={session} loadHealth={() => Promise.resolve(degradedHealth)} />);
    fireEvent.click(await screen.findByRole("button", { name: "Войти" }));
    expect(session.signIn).toHaveBeenCalledOnce();
  });

  it("показывает пользователя, роли и недоступную зависимость", async () => {
    const session = fakeSession({
      name: "Оператор (тест)",
      roles: ["operator"],
    });
    render(<HomePage session={session} loadHealth={() => Promise.resolve(degradedHealth)} />);
    expect(await screen.findByTestId("user-name")).toHaveTextContent("Оператор (тест)");
    expect(screen.getByTestId("user-roles")).toHaveTextContent("Оператор");
    expect(await screen.findByText("Брокер сообщений")).toBeInTheDocument();
    expect(screen.getByText("недоступна")).toBeInTheDocument();
  });

  it("называет связь с PFT по-русски, а не ключом из ответа", async () => {
    const session = fakeSession({
      name: "Оператор (тест)",
      roles: ["operator"],
    });
    const health: HealthReady = {
      status: "ok",
      checks: {
        database: "ok",
        broker: "ok",
        cache: "ok",
        pft_heartbeat: "fail",
      },
    };
    render(<HomePage session={session} loadHealth={() => Promise.resolve(health)} />);
    expect(await screen.findByText("Связь с PFT")).toBeInTheDocument();
    expect(screen.queryByText("pft_heartbeat")).not.toBeInTheDocument();
  });
});

describe("HomePage: сводка алертов", () => {
  it("показывает открытые алерты и сводку за сутки из выборок API", async () => {
    const session = fakeSession({
      name: "Оператор (тест)",
      roles: ["operator"],
    });
    const recent = new Date().toISOString();
    const openAlert = (id: string, severity: string) =>
      ({
        id,
        type_code: "FR-1",
        severity,
        status: "created",
        late: false,
        triggered_at: recent,
      }) as AlertSummary;
    const scanAlerts = vi.fn<AlertsApi["scanAlerts"]>((scan) =>
      Promise.resolve({
        kind: "ok",
        data: {
          items: scan.statuses ? [openAlert("a", "critical"), openAlert("b", "low")] : [openAlert("a", "critical")],
          next_cursor: null,
        },
      }),
    );
    const alertsApi = { scanAlerts } as unknown as AlertsApi;
    render(
      <HomePage
        session={session}
        loadHealth={() => Promise.resolve(degradedHealth)}
        alertsApi={alertsApi}
        onOpenAlerts={() => undefined}
        onNavigate={() => undefined}
      />,
    );
    // Плитка видна сразу с «…», число появляется после ответа API.
    await waitFor(() => expect(screen.getByTestId("open-total")).toHaveTextContent("2"));
    expect(await screen.findByTestId("day-total")).toHaveTextContent("1");
    expect(screen.getByText("Горят сейчас")).toBeInTheDocument();
    const statuses = ["created", "notified", "acknowledged", "escalated"];
    expect(scanAlerts).toHaveBeenCalledWith({ statuses }, null);
    expect(scanAlerts).toHaveBeenCalledWith({ statuses, categories: ["cargo", "link"] }, null);
  });
});

describe("HomePage: просьбы по заказам", () => {
  it("просьбы по заказам не попадают в «Горят сейчас», а собраны по менеджеру", async () => {
    const base = { status: "notified", late: false, severity: "high", triggered_at: new Date().toISOString() };
    const hot = { ...base, id: "h", type_code: "FR-1", category: "cargo" } as AlertSummary;
    const order = { ...base, id: "o", type_code: "TECH-TRIP-DATES", category: "order" } as AlertSummary;
    const items = [hot, { ...order, tms_order_id: "501", manager_name: "Анна Ковальчук" }];
    const scanAlerts: AlertsApi["scanAlerts"] = (scan) =>
      Promise.resolve({ kind: "ok", data: { items: scan.categories ? [hot] : items, next_cursor: null } });
    render(
      <HomePage
        session={fakeSession({ name: "Оператор (тест)", roles: ["operator"] })}
        loadHealth={() => Promise.resolve(degradedHealth)}
        alertsApi={{ scanAlerts } as unknown as AlertsApi}
        onOpenAlerts={() => undefined}
        onNavigate={() => undefined}
      />,
    );
    expect(await screen.findByTestId("manager-row")).toHaveTextContent("Анна Ковальчукдаты501");
    expect(screen.getAllByTestId("open-alert-row")).toHaveLength(1);
  });
});

describe("HomePage: автообновление", () => {
  it("сам обновляется раз в 30 секунд и при сбое оставляет прежние данные", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      let online = true;
      const alert = { id: "a", type_code: "FR-1", severity: "high", status: "created", late: false };
      const items = [{ ...alert, triggered_at: new Date().toISOString() } as AlertSummary];
      const scanAlerts = vi.fn<AlertsApi["scanAlerts"]>(() =>
        online
          ? Promise.resolve({ kind: "ok", data: { items, next_cursor: null } })
          : Promise.reject(new TypeError("Failed to fetch")),
      );
      render(
        <HomePage
          session={fakeSession({ name: "Оператор (тест)", roles: ["operator"] })}
          loadHealth={() => Promise.resolve(degradedHealth)}
          alertsApi={{ scanAlerts } as unknown as AlertsApi}
          onOpenAlerts={() => undefined}
          onNavigate={() => undefined}
        />,
      );
      await waitFor(() => expect(screen.getByTestId("open-total")).toHaveTextContent("1"));
      expect(scanAlerts).toHaveBeenCalledTimes(3);
      online = false;
      await act(() => vi.advanceTimersByTimeAsync(30_000));
      expect(scanAlerts).toHaveBeenCalledTimes(6);
      expect(screen.getByTestId("open-total")).toHaveTextContent("1");
      expect(screen.getByTestId("refreshed")).toHaveTextContent("Не удалось обновить");
    } finally {
      vi.useRealTimers();
    }
  });
});
