// Значение в адресе страницы (?q=…, ?sort=…): ссылку с тем же видом таблицы можно переслать.
import { useCallback, useMemo, useState } from "react";

import { sortFromText, sortToText, type Sort, type Sorting } from "./sorting";

export function useUrlState(name: string): [string, (value: string) => void] {
  const [value, setValue] = useState(() => new URLSearchParams(window.location.search).get(name) ?? "");
  const change = useCallback(
    (next: string) => {
      const params = new URLSearchParams(window.location.search);
      if (next.trim() === "") {
        params.delete(name);
      } else {
        params.set(name, next);
      }
      const search = params.toString();
      window.history.replaceState(null, "", `${window.location.pathname}${search === "" ? "" : `?${search}`}`);
      setValue(next);
    },
    [name],
  );
  return [value, change];
}

/** Порядок таблицы в адресе. fields должен быть константой модуля. */
export function useUrlSort<Field extends string>(fields: readonly Field[]): Sorting<Field> {
  const [text, setText] = useUrlState("sort");
  const sort = useMemo(() => sortFromText(text, fields), [text, fields]);
  const onSort = useCallback((next: Sort<Field> | null) => setText(sortToText(next)), [setText]);
  return { sort, onSort };
}
