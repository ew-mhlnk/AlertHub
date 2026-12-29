import { act, renderHook, waitFor } from "@testing-library/react";

import type { ApiResult } from "../api/alerts";
import { usePagedList } from "./usePagedList";

type Page = ApiResult<{ items: string[]; next_cursor: string | null }>;
const page = (items: string[], next_cursor: string | null): Page => ({ kind: "ok", data: { items, next_cursor } });

describe("usePagedList: обновление", () => {
  it("перечитывает все показанные страницы, а при сбое оставляет прежние строки", async () => {
    let pages: Record<string, Page> = { first: page(["b"], "x"), x: page(["a"], "y") };
    const load = vi.fn((cursor: string | null) => Promise.resolve(pages[cursor ?? "first"] ?? page([], null)));
    const { result, rerender } = renderHook(({ key }) => usePagedList(load, key), { initialProps: { key: 1 } });
    await waitFor(() => expect(result.current.items).toEqual(["b"]));
    act(() => result.current.loadMore());
    await waitFor(() => expect(result.current.items).toEqual(["b", "a"]));

    pages = { first: page(["c"], "z"), z: page(["b"], "x") };
    rerender({ key: 2 });
    expect(result.current).toMatchObject({ items: ["b", "a"], loading: false });
    await waitFor(() => expect(result.current.items).toEqual(["c", "b"]));
    expect(result.current).toMatchObject({ hasMore: true, stale: false });

    load.mockRejectedValue(new TypeError("Failed to fetch"));
    rerender({ key: 3 });
    await waitFor(() => expect(result.current.stale).toBe(true));
    expect(result.current).toMatchObject({ items: ["c", "b"], error: null });
  });

  it("ответ обновления, начатого до «Показать ещё», не стирает новую страницу", async () => {
    const waiting: ((value: Page) => void)[] = [];
    const load = vi.fn(() => new Promise<Page>((resolve) => waiting.push(resolve)));
    const { result, rerender } = renderHook(({ key }) => usePagedList(load, key), { initialProps: { key: 1 } });
    await act(async () => waiting[0]?.(page(["b"], "x")));
    rerender({ key: 2 });
    act(() => result.current.loadMore());
    await act(async () => waiting[2]?.(page(["a"], null)));
    await act(async () => waiting[1]?.(page(["b"], "x")));
    expect(result.current).toMatchObject({ items: ["b", "a"], hasMore: false });
  });
});
