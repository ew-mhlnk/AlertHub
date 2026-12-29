import type { AlertSummary } from "../../api/alerts";
import { ageLabel, axisMax, bucketByHour, byUrgency, countBySeverity } from "./alertStrip";

const NOW = Date.parse("2026-12-17T09:30:00Z");

function alert(id: string, severity: string, triggeredAt: string): AlertSummary {
  return {
    id,
    type_code: "FR-1",
    severity,
    status: "created",
    late: false,
    triggered_at: triggeredAt,
  } as AlertSummary;
}

describe("сводки обзора", () => {
  it("раскладывает алерты по часам, последний столбец — текущий час, старше суток не считаются", () => {
    const buckets = bucketByHour(
      [
        alert("a", "critical", "2026-12-17T09:05:00Z"),
        alert("b", "low", "2026-12-17T09:59:00Z"),
        alert("c", "high", "2026-12-16T10:00:00Z"),
        alert("d", "high", "2026-12-16T09:59:59Z"),
      ],
      NOW,
    );
    expect(buckets).toHaveLength(24);
    expect(buckets[23]?.counts).toEqual({
      low: 1,
      medium: 0,
      high: 0,
      critical: 1,
    });
    expect(buckets[0]?.counts.high).toBe(1);
    expect(buckets.reduce((sum, bucket) => sum + bucket.total, 0)).toBe(3);
  });

  it("неизвестная важность считается низкой и не теряется", () => {
    expect(countBySeverity([alert("a", "weird", "2026-12-17T09:00:00Z")]).low).toBe(1);
  });

  it("ставит важные выше, а внутри одной важности — новые выше", () => {
    const sorted = byUrgency([
      alert("old-critical", "critical", "2026-12-17T01:00:00Z"),
      alert("low", "low", "2026-12-17T09:00:00Z"),
      alert("new-critical", "critical", "2026-12-17T08:00:00Z"),
    ]);
    expect(sorted.map((item) => item.id)).toEqual(["new-critical", "old-critical", "low"]);
  });

  it("подписывает возраст алерта минутами, часами и днями", () => {
    expect(ageLabel("2026-12-17T09:25:00Z", NOW)).toBe("5 мин");
    expect(ageLabel("2026-12-17T06:30:00Z", NOW)).toBe("3 ч");
    expect(ageLabel("2026-12-14T09:30:00Z", NOW)).toBe("3 дн");
  });

  it("верх оси не меньше максимума, а середина шкалы — целое число", () => {
    for (const max of [0, 1, 3, 4, 5, 17, 99, 101, 2345]) {
      expect(axisMax(max)).toBeGreaterThanOrEqual(max);
      expect(axisMax(max) % 2).toBe(0);
    }
    expect(axisMax(3)).toBe(4);
    expect(axisMax(17)).toBe(18);
  });
});
