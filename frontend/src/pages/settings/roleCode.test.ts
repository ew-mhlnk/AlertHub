import { describe, expect, it } from "vitest";

import { parsePositions, roleCode } from "./roleCode";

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

it("разбирает коды должностей и убирает повторы", () => {
  expect(parsePositions(" 0, 7 29;7 ")).toEqual(["0", "7", "29"]);
});
