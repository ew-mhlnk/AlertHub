// Заголовок столбца с сортировкой: щелчок меняет направление, третий возвращает обычный порядок.
import { ArrowDownIcon, ArrowUpIcon, ChevronsUpDownIcon } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "../lib/utils";
import { nextSort, type Sorting } from "./sorting";
import { TableHead } from "./ui/table";

interface SortHeadProps<Field extends string> {
  field: Field;
  sorting: Sorting<Field>;
  /** С чего начать: время, важность и количества интереснее от больших к меньшим. */
  descFirst?: boolean;
  className?: string;
  children: ReactNode;
}

export function SortHead<Field extends string>({
  field,
  sorting,
  descFirst,
  className,
  children,
}: SortHeadProps<Field>) {
  const { sort, onSort } = sorting;
  const active = sort?.field === field;
  const Icon = !active ? ChevronsUpDownIcon : sort.desc ? ArrowDownIcon : ArrowUpIcon;
  return (
    <TableHead className={className} aria-sort={!active ? undefined : sort.desc ? "descending" : "ascending"}>
      <button
        type="button"
        onClick={() => onSort(nextSort(sort, field, descFirst ?? false))}
        className={cn(
          "-mx-1 inline-flex h-7 cursor-pointer items-center gap-1 rounded px-1 hover:text-foreground",
          active && "text-foreground",
        )}
      >
        {children}
        <Icon aria-hidden className={cn("size-3.5", !active && "opacity-50")} />
      </button>
    </TableHead>
  );
}
