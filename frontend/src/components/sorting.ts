// Сортировка таблиц: порядок в виде «поле.направление» для адреса, параметры для API и сортировка строк на месте.

export interface Sort<Field extends string = string> {
  field: Field;
  desc: boolean;
}

/** Порядок таблицы и его смена; null — обычный порядок списка. */
export interface Sorting<Field extends string = string> {
  sort: Sort<Field> | null;
  onSort: (sort: Sort<Field> | null) => void;
}

/** Щелчки по заголовку: первое направление, обратное, обычный порядок. */
export function nextSort<Field extends string>(
  current: Sort<Field> | null,
  field: Field,
  descFirst: boolean,
): Sort<Field> | null {
  if (current?.field !== field) {
    return { field, desc: descFirst };
  }
  return current.desc === descFirst ? { field, desc: !descFirst } : null;
}

export function sortToText(sort: Sort | null): string {
  return sort === null ? "" : `${sort.field}.${sort.desc ? "desc" : "asc"}`;
}

/** Порядок из адреса; чужое поле или направление — обычный порядок. */
export function sortFromText<Field extends string>(text: string, fields: readonly Field[]): Sort<Field> | null {
  const [name, direction] = text.split(".");
  const field = fields.find((item) => item === name);
  return field === undefined || (direction !== "asc" && direction !== "desc")
    ? null
    : { field, desc: direction === "desc" };
}

/** Параметры sort и order для API. */
export function sortParams(sort: Sort | null | undefined): { sort: string | null; order: string | null } {
  return sort ? { sort: sort.field, order: sort.desc ? "desc" : "asc" } : { sort: null, order: null };
}

export type SortValue = string | number | null | undefined;

/** Сравнение значений столбца: текст по алфавиту, числа внутри текста по величине, пустые всегда в конце. */
export function compareValues(left: SortValue, right: SortValue, desc: boolean): number {
  const [noLeft, noRight] = [left, right].map((value) => value === null || value === undefined || value === "");
  if (noLeft || noRight) {
    return Number(noLeft) - Number(noRight);
  }
  const order =
    typeof left === "number" && typeof right === "number"
      ? left - right
      : String(left).localeCompare(String(right), "ru", { numeric: true });
  return desc ? -order : order;
}
