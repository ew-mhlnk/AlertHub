// Поиск и сортировка таблицы, строки которой уже все в браузере. Списки по страницам сортирует API (useUrlSort).
import { useMemo } from "react";

import { compareValues, sortFromText, sortToText, type Sorting, type SortValue } from "./sorting";
import { useUrlState } from "./useUrlState";

interface TableViewOptions<Item, Field extends string> {
  /** Значение каждого столбца для сортировки. */
  columns: Record<Field, (item: Item) => SortValue>;
  /** Текст строки, по которому ищут. */
  search: (item: Item) => string;
  /**
   * Для таблиц, которые правят прямо в строках: порядок пересчитывается, только когда меняется это значение,
   * поиск или сортировка. Иначе строка уезжала бы из-под курсора посреди ввода.
   */
  heldBy?: string;
}

export interface TableView<Item, Field extends string> extends Sorting<Field> {
  /** Строки для показа; index — место в исходном списке, по нему строку меняют и удаляют. */
  rows: { item: Item; index: number }[];
  query: string;
  onQuery: (query: string) => void;
  /** Без поиска и сортировки: например, чтобы была видна добавленная строка. */
  clear: () => void;
}

export function useTableView<Item, Field extends string>(
  items: Item[],
  { columns, search, heldBy }: TableViewOptions<Item, Field>,
): TableView<Item, Field> {
  const [query, onQuery] = useUrlState("q");
  const [sortText, setSortText] = useUrlState("sort");
  const version = heldBy ?? {};
  const { sort, order } = useMemo(() => {
    const chosen = sortFromText(sortText, Object.keys(columns) as Field[]);
    const needle = query.trim().toLowerCase();
    const found = items
      .map((item, index) => ({ item, index }))
      .filter(({ item }) => needle === "" || search(item).toLowerCase().includes(needle));
    if (chosen !== null) {
      const value = columns[chosen.field];
      found.sort((left, right) => compareValues(value(left.item), value(right.item), chosen.desc));
    }
    return { sort: chosen, order: found.map(({ index }) => index) };
  }, [query, sortText, version]); // eslint-disable-line react-hooks/exhaustive-deps
  const rows = order.flatMap((index) => {
    const item = items[index];
    return item === undefined ? [] : [{ item, index }];
  });
  const clear = () => {
    onQuery("");
    setSortText("");
  };
  return { rows, sort, onSort: (next) => setSortText(sortToText(next)), query, onQuery, clear };
}
