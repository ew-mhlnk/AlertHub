// Поиск в карточке над таблицей: строки отбираются сразу при вводе.
import { SearchIcon } from "lucide-react";

import { Input } from "./ui/input";

interface TableSearchProps {
  placeholder: string;
  value: string;
  onChange: (value: string) => void;
}

export function TableSearch({ placeholder, value, onChange }: TableSearchProps) {
  return (
    <div className="border-b p-3">
      <div className="relative max-w-md">
        <SearchIcon aria-hidden className="pointer-events-none absolute top-2.5 left-3 size-4 text-muted-foreground" />
        <Input
          type="search"
          className="pl-9"
          placeholder={placeholder}
          aria-label={placeholder}
          value={value}
          onChange={(event) => onChange(event.target.value)}
        />
      </div>
    </div>
  );
}

/** Вместо строк, когда поиск ничего не нашёл. */
export function NothingFound() {
  return <p className="px-4 py-8 text-center text-sm text-muted-foreground">Ничего не найдено</p>;
}
