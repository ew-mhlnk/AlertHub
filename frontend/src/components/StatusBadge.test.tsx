import { render, screen } from "@testing-library/react";

import { StatusBadge } from "./StatusBadge";

describe("StatusBadge", () => {
  it("показывает, что зависимость работает", () => {
    render(<StatusBadge label="База данных" healthy={true} />);
    expect(screen.getByText("работает")).toBeInTheDocument();
  });

  it("показывает, что зависимость недоступна", () => {
    render(<StatusBadge label="Кэш" healthy={false} />);
    expect(screen.getByText("недоступна")).toBeInTheDocument();
  });
});
