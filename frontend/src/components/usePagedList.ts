// Список, который читается страницами по курсору: первая страница при смене запроса и «Показать ещё».
import { useCallback, useEffect, useState } from "react";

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
}

interface PageState<Item> {
  load: Loader<Item> | null;
  items: Item[];
  cursor: string | null;
  error: string | null;
  loadingMore: boolean;
}

/** load — функция страницы по курсору; новая функция (другие фильтры) начинает список заново. */
export function usePagedList<Item>(load: Loader<Item>): PagedList<Item> {
  const [state, setState] = useState<PageState<Item>>({
    load: null,
    items: [],
    cursor: null,
    error: null,
    loadingMore: false,
  });

  const apply = useCallback(
    (source: Loader<Item>, append: boolean, response: ApiResult<Paged<Item>>) =>
      setState((previous) => {
        if (response.kind === "error") {
          return { ...previous, load: source, error: response.message, loadingMore: false };
        }
        const items = append ? [...previous.items, ...response.data.items] : response.data.items;
        return { load: source, items, cursor: response.data.next_cursor, error: null, loadingMore: false };
      }),
    [],
  );

  useEffect(() => {
    let cancelled = false;
    void load(null).then((response) => {
      if (!cancelled) {
        apply(load, false, response);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [load, apply]);

  const loadMore = useCallback(() => {
    if (state.cursor === null) {
      return;
    }
    setState((previous) => ({ ...previous, loadingMore: true }));
    void load(state.cursor).then((response) => apply(load, true, response));
  }, [state.cursor, load, apply]);

  // Пока первая страница нового запроса не пришла, старые строки не показываем.
  const current = state.load === load;
  return {
    items: current ? state.items : [],
    loading: !current || state.loadingMore,
    error: current ? state.error : null,
    hasMore: current && state.cursor !== null,
    loadMore,
  };
}
