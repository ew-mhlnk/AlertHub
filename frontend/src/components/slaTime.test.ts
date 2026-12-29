import { slaView } from "./slaTime";

const NOW = Date.parse("2026-12-29T16:00:00Z");
const at = (minutes: number, slaMin = 15) => ({
  level: 0,
  due_at: new Date(NOW + minutes * 60_000).toISOString(),
  sla_sec: slaMin * 60,
});

describe("slaView", () => {
  it("меняет тон: есть время, скоро выйдет, просрочен", () => {
    expect(slaView(at(10), NOW)).toMatchObject({ tone: "calm", label: "осталось 10 мин" });
    expect(slaView(at(4), NOW)).toMatchObject({ tone: "soon", label: "осталось 4 мин" });
    expect(slaView(at(-12), NOW)).toEqual({ tone: "overdue", label: "просрочен на 12 мин", share: 1 });
  });

  it("пишет крупные сроки двумя единицами, а последнюю минуту — словами", () => {
    expect(slaView(at(80, 120), NOW).label).toBe("осталось 1 ч 20 мин");
    expect(slaView(at(120, 120), NOW).label).toBe("осталось 2 ч");
    expect(slaView(at(-(24 * 60 + 125)), NOW).label).toBe("просрочен на 1 дн 2 ч");
    expect(slaView(at(0.5), NOW).label).toBe("меньше минуты");
    expect(slaView(at(0), NOW).label).toBe("срок вышел");
  });
});
