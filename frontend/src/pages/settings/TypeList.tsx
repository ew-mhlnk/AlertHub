// Список типов алертов слева: выбор типа для настройки. Выключенные типы приглушены.
import { cn } from "../../lib/utils";
import type { AlertTypeRecord } from "./model";

interface TypeListProps {
  types: AlertTypeRecord[];
  selected: string | null;
  onSelect: (code: string) => void;
  badge?: (code: string) => string;
}

export function TypeList({ types, selected, onSelect, badge }: TypeListProps) {
  return (
    <nav aria-label="Типы алертов" className="flex flex-col gap-0.5 self-start lg:sticky lg:top-0">
      {types.map((type) => (
        <button
          key={type.code}
          onClick={() => onSelect(type.code)}
          aria-pressed={selected === type.code}
          className={cn(
            "flex items-center gap-2 rounded-md px-3 py-2 text-left text-sm hover:bg-muted aria-pressed:bg-accent aria-pressed:font-medium",
            type.active === false && "opacity-50",
          )}
        >
          <span className="flex-1">
            {type.title}
            <span className="block font-mono text-xs font-normal text-muted-foreground">{type.code}</span>
          </span>
          {badge && <span className="text-xs text-muted-foreground">{badge(type.code)}</span>}
        </button>
      ))}
    </nav>
  );
}
