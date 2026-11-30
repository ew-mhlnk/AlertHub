import { rolesFromClaims } from "./roles";

describe("rolesFromClaims", () => {
  it("оставляет только известные роли консоли", () => {
    expect(rolesFromClaims({ roles: ["operator", "superuser", 42, "auditor"] })).toEqual(["operator", "auditor"]);
  });

  it("возвращает пустой список, если claim roles нет или он не массив", () => {
    expect(rolesFromClaims({})).toEqual([]);
    expect(rolesFromClaims({ roles: "admin" })).toEqual([]);
  });
});
