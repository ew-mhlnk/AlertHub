import { fireEvent, render, screen } from "@testing-library/react";

import type { AlertDetails, AlertEvidence, EvidenceNorm } from "../../api/alerts";
import { chartScale, degrees, deviationLabel } from "./chartScale";
import { EvidenceCard } from "./EvidenceCard";
import { nextLevels, reachedLevels } from "./escalationView";
import { distanceLabel } from "./Place";

const NORM: EvidenceNorm = { metric: "temperature", low: 2, high: 6, setpoint: 4 };
const point = (minute: number, value: number) => ({
  recorded_at: new Date(Date.UTC(2026, 11, 29, 12, minute)).toISOString(),
  sensor: "S1",
  value,
});
const EVIDENCE: AlertEvidence = {
  triggered_at: point(10, 0).recorded_at,
  norm: NORM,
  points: [point(0, 5), point(10, 6.2), point(20, 14.2)],
  points_total: 3,
  position: null,
};

describe("график доказательств", () => {
  it("ось включает норму и все показания, деления целые", () => {
    const scale = chartScale(EVIDENCE.points, NORM);
    expect(scale.min).toBeLessThan(2);
    expect(scale.max).toBeGreaterThan(14.2);
    expect(scale.ticks.every(Number.isInteger)).toBe(true);
    expect(chartScale([point(0, 5)], NORM).to).toBeGreaterThan(chartScale([point(0, 5)], NORM).from);
  });

  it("называет отклонение словами", () => {
    expect(degrees(-18)).toBe("−18 °C");
    expect(deviationLabel(6.2, NORM)).toBe("выше нормы на 0,2 °C");
    expect(deviationLabel(-1, NORM)).toBe("ниже нормы на 3 °C");
    expect(deviationLabel(6, NORM)).toBe("в норме");
  });

  it("показывает последнее значение, точку срабатывания, подсказку с клавиатуры и таблицу", () => {
    render(<EvidenceCard evidence={EVIDENCE} norm={NORM} />);
    expect(screen.getByTestId("last-value")).toHaveTextContent("+14,2 °C");
    expect(screen.getByTestId("trigger-point")).toBeInTheDocument();
    fireEvent.keyDown(screen.getByRole("group"), { key: "ArrowLeft" });
    expect(screen.getByRole("status")).toHaveTextContent("+14,2 °C");
    fireEvent.click(screen.getByRole("button", { name: "Таблицей" }));
    expect(screen.getAllByRole("row")).toHaveLength(4);
  });
});

describe("цепочка эскалации", () => {
  const now = Date.UTC(2026, 11, 29, 12, 0);
  const assignment = (level: number, role: string, status: string) => ({ id: `${level}`, level, role, status });
  const alert = {
    status: "escalated",
    assignments: [assignment(0, "driver", "timed_out"), assignment(1, "manager", "pending")],
    response_deadline: { level: 1, due_at: new Date(now + 8 * 60_000).toISOString(), sla_sec: 900 },
    next_levels: [
      { level: 2, role: "dispatcher", sla_sec: 900 },
      { level: 3, role: "admin", sla_sec: 900 },
    ],
  } as unknown as AlertDetails;

  it("различает не ответившего, ожидаемого и следующих", () => {
    expect(reachedLevels(alert, false).map((level) => [level.title, level.tone])).toEqual([
      ["Водитель", "missed"],
      ["Менеджер", "waiting"],
    ]);
    const clock = (minutes: number) =>
      new Date(now + minutes * 60_000).toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" });
    expect(nextLevels(alert, now).map((level) => level.note)).toEqual([
      `подключится в ${clock(8)}`,
      `подключится в ${clock(23)}`,
    ]);
  });

  it("у закрытого алерта никого не ждёт", () => {
    expect(reachedLevels(alert, true)[1]).toMatchObject({ tone: "idle", note: "ответ не понадобился" });
  });
});

it("расстояние пишется метрами и километрами", () => {
  expect([350, 4200, 128_400].map(distanceLabel)).toEqual(["350 м", "4,2 км", "128 км"]);
});
