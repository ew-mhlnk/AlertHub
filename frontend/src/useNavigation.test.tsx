import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";

import { LeaveGuardProvider, useUnsavedChanges } from "./components/LeaveGuard";
import { useNavigation } from "./useNavigation";

function Settings({ dirty }: { dirty: boolean }) {
  useUnsavedChanges(dirty);
  return <p>Настройки</p>;
}

function Console({ dirty }: { dirty: boolean }) {
  const { path, navigate } = useNavigation();
  return (
    <>
      <button onClick={() => navigate("/alerts")}>Алерты</button>
      {path === "/settings" ? <Settings dirty={dirty} /> : <p>Страница {path}</p>}
    </>
  );
}

const show = (dirty: boolean) =>
  render(
    <LeaveGuardProvider>
      <Console dirty={dirty} />
    </LeaveGuardProvider>,
  );

const closesQuietly = () => window.dispatchEvent(new Event("beforeunload", { cancelable: true }));

describe("несохранённые изменения", () => {
  beforeEach(() => {
    window.history.replaceState(null, "", "/before");
    window.history.pushState(null, "", "/settings");
  });

  it("без правок переход и закрытие вкладки ничего не спрашивают", () => {
    show(false);
    expect(closesQuietly()).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Алерты" }));
    expect(screen.getByText("Страница /alerts")).toBeInTheDocument();
  });

  it("с правками спрашивает: «Остаться» оставляет, «Уйти» уводит и снимает защиту", () => {
    show(true);
    expect(closesQuietly()).toBe(false);
    fireEvent.click(screen.getByText("Алерты"));
    fireEvent.click(screen.getByRole("button", { name: "Остаться" }));
    expect(screen.getByText("Настройки")).toBeInTheDocument();
    expect(window.location.pathname).toBe("/settings");
    fireEvent.click(screen.getByText("Алерты"));
    fireEvent.click(screen.getByRole("button", { name: "Уйти без сохранения" }));
    expect(screen.getByText("Страница /alerts")).toBeInTheDocument();
    expect(closesQuietly()).toBe(true);
  });

  it("«Назад» в браузере тоже спрашивает и до ответа не меняет адрес", async () => {
    show(true);
    act(() => window.history.back());
    expect(await screen.findByText("Уйти без сохранения?")).toBeInTheDocument();
    expect(window.location.pathname).toBe("/settings");
    fireEvent.click(screen.getByRole("button", { name: "Уйти без сохранения" }));
    await waitFor(() => expect(screen.getByText("Страница /before")).toBeInTheDocument());
    expect(window.location.pathname).toBe("/before");
  });
});
