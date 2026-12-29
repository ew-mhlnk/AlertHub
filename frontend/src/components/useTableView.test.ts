import { act, renderHook } from "@testing-library/react";

import { useTableView } from "./useTableView";

interface Row {
  name: string;
  count: number | null;
}

const ROWS: Row[] = [
  { name: "Борт 10", count: 1 },
  { name: "Борт 9", count: null },
  { name: "Ангар", count: 5 },
];
const COLUMNS = { name: (row: Row) => row.name, count: (row: Row) => row.count };

function view(held: { heldBy?: string } = {}) {
  return renderHook(({ rows }) => useTableView(rows, { columns: COLUMNS, search: (row) => row.name, ...held }), {
    initialProps: { rows: ROWS },
  });
}

describe("поиск и сортировка на месте", () => {
  beforeEach(() => window.history.replaceState(null, "", "/settings"));

  it("числа в тексте идут по величине, пустые всегда в конце, порядок хранится в адресе", () => {
    const { result } = view();
    const indexes = () => result.current.rows.map((row) => row.index);
    act(() => result.current.onSort({ field: "name", desc: false }));
    expect(indexes()).toEqual([2, 1, 0]);
    act(() => result.current.onSort({ field: "count", desc: true }));
    expect(indexes()).toEqual([2, 0, 1]);
    act(() => result.current.onSort({ field: "count", desc: false }));
    expect(indexes()).toEqual([0, 2, 1]);
    act(() => result.current.onQuery("борт"));
    expect(indexes()).toEqual([0, 1]);
    expect(new URLSearchParams(window.location.search).get("sort")).toBe("count.asc");
    act(() => result.current.clear());
    expect(indexes()).toEqual([0, 1, 2]);
    expect(window.location.search).toBe("");
  });

  it("при правке в строке она остаётся на месте", () => {
    const { result, rerender } = view({ heldBy: "1:3" });
    act(() => result.current.onSort({ field: "name", desc: false }));
    rerender({ rows: ROWS.map((row, index) => (index === 2 ? { ...row, name: "Я" } : row)) });
    expect(result.current.rows.map((row) => row.item.name)).toEqual(["Я", "Борт 9", "Борт 10"]);
  });
});
