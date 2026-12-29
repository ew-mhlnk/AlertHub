import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import type { AdminApi } from "../../api/admin";
import { WorkingHoursPage } from "./WorkingHoursPage";

const HOURS = { timezone: "Europe/Minsk", shifts: [{ weekdays: [1, 2, 3, 4, 5], from: "08:30", to: "17:00" }] };
const OTHER = { key: "digest_threshold", value: 10, description: "Порог сводки" };
const DIRECTORIES: Record<string, object[]> = {
  parameters: [OTHER, { key: "working_hours", value: HOURS, description: "Рабочие часы" }],
  alert_types: [
    { code: "FR-1", title: "Температура вне нормы", office_hours: false },
    { code: "TECH-TRIP-TEMP", title: "Не указана температура", office_hours: true },
  ],
};

function fakeApi() {
  const replaceDirectory = vi.fn(() => Promise.resolve({ kind: "ok" }));
  const getDirectory = (name: string) =>
    Promise.resolve({ kind: "ok", etag: '"3"', data: { revision: 3, items: DIRECTORIES[name] } });
  return { api: { getDirectory, replaceDirectory } as unknown as AdminApi, replaceDirectory };
}

describe("WorkingHoursPage", () => {
  it("добавляет субботу и меняет часы, не трогая другие параметры", async () => {
    const { api, replaceDirectory } = fakeApi();
    render(<WorkingHoursPage api={api} canEdit />);
    fireEvent.click(await screen.findByRole("button", { name: "Сб" }));
    fireEvent.change(screen.getByLabelText("До"), { target: { value: "18:00" } });
    fireEvent.change(screen.getByLabelText("Причина изменения"), { target: { value: "работаем в субботу" } });
    fireEvent.click(screen.getByRole("button", { name: "Сохранить" }));
    const value = { ...HOURS, shifts: [{ weekdays: [1, 2, 3, 4, 5, 6], from: "08:30", to: "18:00" }] };
    await waitFor(() =>
      expect(replaceDirectory).toHaveBeenCalledWith("parameters", '"3"', "работаем в субботу", [
        OTHER,
        { key: "working_hours", value, description: "Рабочие часы" },
      ]),
    );
  });

  it("показывает, какие типы молчат вне рабочих часов", async () => {
    render(<WorkingHoursPage api={fakeApi().api} canEdit />);
    expect(await screen.findByText("Не указана температура")).toBeInTheDocument();
    expect(screen.queryByText("Температура вне нормы")).not.toBeInTheDocument();
  });

  it("без права менять настройки дни и часы только видны", async () => {
    render(<WorkingHoursPage api={fakeApi().api} canEdit={false} />);
    expect(await screen.findByRole("button", { name: "Сб" })).toBeDisabled();
    expect(screen.getByLabelText("С")).toBeDisabled();
  });
});
