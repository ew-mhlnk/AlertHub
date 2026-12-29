import { fireEvent, render, screen } from "@testing-library/react";

import { RoleDialog } from "./RoleDialog";

const POSITIONS = [
  { code: "0", title: "Бухгалтер", employees: 4 },
  { code: "7", title: "Диспетчер", employees: 6 },
  { code: "29", title: null, employees: 1 },
];

it("должности роли выбираются по названию, выбранный код без сотрудников не теряется", () => {
  const onApply = vi.fn();
  const role = { code: "dispatcher", title: "Дежурный диспетчер", position_codes: ["99"] };
  render(<RoleDialog role={role} positions={POSITIONS} onClose={vi.fn()} onApply={onApply} />);
  fireEvent.click(screen.getByRole("button", { name: "Должности в TMS" }));
  expect(screen.getByRole("checkbox", { name: "Должность 99" })).toBeChecked();
  expect(screen.getByRole("checkbox", { name: "Должность 29" })).toBeInTheDocument();

  const search = screen.getByRole("searchbox", { name: "Найти должность" });
  fireEvent.change(search, { target: { value: "дисп" } });
  expect(screen.queryByRole("checkbox", { name: "Бухгалтер" })).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("checkbox", { name: "Диспетчер" }));
  fireEvent.change(search, { target: { value: "31" } });
  fireEvent.click(screen.getByRole("checkbox", { name: "Должность 31" }));
  fireEvent.click(screen.getByRole("button", { name: "Убрать: Должность 99" }));
  fireEvent.click(screen.getByRole("button", { name: "Применить" }));
  expect(onApply).toHaveBeenCalledExactlyOnceWith({ ...role, position_codes: ["7", "31"] });
});
