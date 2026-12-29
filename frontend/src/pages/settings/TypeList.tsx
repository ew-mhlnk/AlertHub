// Список типов алертов слева, по группам: выбор типа для настройки. Выключенные типы приглушены.
import { Card, CardHeader, CardTitle } from "../../components/ui/card";
import { cn } from "../../lib/utils";
import { CATEGORY_LABELS } from "../../components/alertLabels";
import { CategoryIcon } from "../../components/CategoryIcon";
import { groupTypes, type AlertTypeRecord } from "./model";

interface TypeListProps {
  types: AlertTypeRecord[];
  selected: string | null;
  onSelect: (code: string) => void;
  badge?: (code: string) => string;
}

export function TypeList({ types, selected, onSelect, badge }: TypeListProps) {
  return (
    <Card className="self-start">
      <CardHeader>
        <CardTitle>Типы алертов</CardTitle>
      </CardHeader>
      <nav aria-label="Типы алертов" className="flex flex-col gap-0.5 p-2">
        {groupTypes(types).map(([category, items]) => (
          <section
            key={category}
            aria-label={CATEGORY_LABELS[category]}
            className="flex flex-col gap-0.5 pb-2 last:pb-0"
          >
            <h3 className="flex items-center gap-2 px-2 pt-2 pb-1 text-xs font-semibold text-muted-foreground">
              <CategoryIcon category={category} decorative /> {CATEGORY_LABELS[category]}
            </h3>
            {items.map((type) => (
              <button
                key={type.code}
                onClick={() => onSelect(type.code)}
                aria-pressed={selected === type.code}
                className={cn(
                  "flex items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-muted aria-pressed:bg-accent aria-pressed:font-medium",
                  type.active === false && "opacity-50",
                )}
              >
                <span className="min-w-0 flex-1">
                  {type.title}
                  <span className="block font-mono text-xs font-normal text-muted-foreground">{type.code}</span>
                </span>
                {badge && <span className="shrink-0 text-xs text-muted-foreground">{badge(type.code)}</span>}
              </button>
            ))}
          </section>
        ))}
      </nav>
    </Card>
  );
}
