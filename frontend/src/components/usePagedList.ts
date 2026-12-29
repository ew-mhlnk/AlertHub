// Список, который читается страницами по курсору: первая страница при смене запроса, «Показать ещё» и обновление.
import { useCallback, useEffect, useRef, useState } from "react";

import type { ApiResult } from "../api/alerts";

interface Paged<Item> {
  items: Item[];
  next_cursor: string | null;
}

type Loader<Item> = (cursor: string | null) => Promise<ApiResult<Paged<Item>>>;

export interface PagedList<Item> {
  items: Item[];
  loading: boolean;
  error: string | null;
  hasMore: boolean;
  loadMore: () => void;
  /** Когда данные прочитаны успешно, мс от эпохи; null — ещё ни разу. */
  loadedAt: number | null;
  /** Последнее обновление не удалось: на экране прежние строки. */
  stale: boolean;
}

/** Короткий список целиком, одной страницей: его ищут и сортируют на месте. load запоминайте через useMemo. */
export function allPages<Item>(load: Loader<Item>): Loader<Item> {
  return async () => {
    const response = await readPages(load, null, Infinity);
    return response.kind === "error"
      ? { ...response, status: 0 }
      : { kind: "ok", data: { items: response.items, next_cursor: null } };
  };
}

interface PageState<Item> {
  load: Loader<Item> | null;
  items: Item[];
  cursor: string | null;
  /** Сколько страниц на экране: столько же читает обновление. */
  pages: number;
  error: string | null;
  loadingMore: boolean;
  loadedAt: number | null;
  stale: boolean;
}

const EMPTY = { items: [], cursor: null, pages: 0, error: null, loadingMore: false, loadedAt: null, stale: false };
const NO_CONNECTION = { kind: "error", status: 0, message: "Нет связи с сервером" } as const;

type ReadResult<Item> =
  { kind: "ok"; items: Item[]; cursor: string | null; read: number } | { kind: "error"; message: string };

async function readPages<Item>(load: Loader<Item>, from: string | null, pages: number): Promise<ReadResult<Item>> {
  const items: Item[] = [];
  let cursor = from;
  let read = 0;
  do {
    const response = await load(cursor).catch(() => NO_CONNECTION);
    if (response.kind === "error") {
      return response;
    }
    items.push(...response.data.items);
    cursor = response.data.next_cursor;
    read += 1;
  } while (cursor !== null && read < pages);
  return { kind: "ok", items, cursor, read };
}

function withNextPage<Item>(previous: PageState<Item>, response: ReadResult<Item>): PageState<Item> {
  if (response.kind === "error") {
    return { ...previous, error: response.message, loadingMore: false };
  }
  const items = [...previous.items, ...response.items];
  return { ...previous, items, cursor: response.cursor, pages: previous.pages + 1, error: null, loadingMore: false };
}

/**
 * load — функция страницы по курсору; новая функция (другие фильтры) начинает список заново.
 * Новый refreshKey перечитывает все показанные страницы: строки не мигают, а при сбое остаются прежние.
 */
export function usePagedList<Item>(load: Loader<Item>, refreshKey?: number): PagedList<Item> {
  const [state, setState] = useState<PageState<Item>>({ ...EMPTY, load: null });
  const latest = useRef(state);
  // Номер последнего запроса: ответ на более ранний уже не нужен.
  const request = useRef(0);
  useEffect(() => {
    latest.current = state;
  }, [state]);

  useEffect(() => {
    const shown = latest.current;
    const again = shown.load === load && shown.loadedAt !== null;
    if (again && shown.loadingMore) {
      return; // дочитывается следующая страница: обновимся в следующий раз
    }
    request.current += 1;
    const id = request.current;
    void readPages(load, null, again ? shown.pages : 1).then((response) => {
      if (id !== request.current) {
        return;
      }
      if (response.kind === "error") {
        setState((previous) => (again ? { ...previous, stale: true } : { ...EMPTY, load, error: response.message }));
        return;
      }
      const { items, cursor, read } = response;
      setState({ ...EMPTY, load, items, cursor, pages: read, loadedAt: Date.now() });
    });
  }, [load, refreshKey]);

  useEffect(
    () => () => {
      request.current += 1;
    },
    [],
  );

  const loadMore = useCallback(() => {
    if (state.cursor === null) {
      return;
    }
    request.current += 1;
    const id = request.current;
    setState((previous) => ({ ...previous, loadingMore: true }));
    void readPages(load, state.cursor, 1).then((response) => {
      if (id !== request.current) {
        return;
      }
      setState((previous) => withNextPage(previous, response));
    });
  }, [state.cursor, load]);

  return { ...shownRows(state, load), loadMore };
}

/** Пока первая страница нового запроса не пришла, старые строки не показываем. */
function shownRows<Item>(state: PageState<Item>, load: Loader<Item>): Omit<PagedList<Item>, "loadMore"> {
  if (state.load !== load) {
    return { items: [], loading: true, error: null, hasMore: false, loadedAt: null, stale: false };
  }
  const { items, loadingMore, error, cursor, loadedAt, stale } = state;
  return { items, loading: loadingMore, error, hasMore: cursor !== null, loadedAt, stale };
}
