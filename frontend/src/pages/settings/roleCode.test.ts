import { describe, expect, it } from "vitest";

import { roleCode } from "./roleCode";

describe("roleCode", () => {
  it("делает код из русского названия", () => {
    expect(roleCode("Бухгалтерия", [])).toBe("buhgalteriya");
    expect(roleCode("2-я смена (ночь)", [])).toBe("ya_smena_noch");
    expect(roleCode("№ 5", [])).toBe("role");
  });

  it("не повторяет занятый код", () => {
    expect(roleCode("Механик", [{ code: "mehanik", title: "Механик" }])).toBe("mehanik_2");
  });
});
