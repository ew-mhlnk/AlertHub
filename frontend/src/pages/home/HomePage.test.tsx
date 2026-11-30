import { fireEvent, render, screen } from "@testing-library/react";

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

const degradedHealth: HealthReady = { status: "fail", checks: { database: "ok", broker: "fail", cache: "ok" } };

describe("HomePage", () => {
  it("предлагает войти, если пользователь не вошёл", async () => {
    const session = fakeSession(null);
    render(<HomePage session={session} loadHealth={() => Promise.resolve(degradedHealth)} />);
    fireEvent.click(await screen.findByRole("button", { name: "Войти" }));
    expect(session.signIn).toHaveBeenCalledOnce();
  });

  it("показывает пользователя, роли и недоступную зависимость", async () => {
    const session = fakeSession({ name: "Оператор (тест)", roles: ["operator"] });
    render(<HomePage session={session} loadHealth={() => Promise.resolve(degradedHealth)} />);
    expect(await screen.findByTestId("user-name")).toHaveTextContent("Оператор (тест)");
    expect(screen.getByTestId("user-roles")).toHaveTextContent("operator");
    expect(await screen.findByText("Брокер сообщений")).toBeInTheDocument();
    expect(screen.getByText("недоступна")).toBeInTheDocument();
  });

  it("называет связь с PFT по-русски, а не ключом из ответа", async () => {
    const session = fakeSession({ name: "Оператор (тест)", roles: ["operator"] });
    const health: HealthReady = {
      status: "ok",
      checks: { database: "ok", broker: "ok", cache: "ok", pft_heartbeat: "fail" },
    };
    render(<HomePage session={session} loadHealth={() => Promise.resolve(health)} />);
    expect(await screen.findByText("Связь с PFT")).toBeInTheDocument();
    expect(screen.queryByText("pft_heartbeat")).not.toBeInTheDocument();
  });
});
