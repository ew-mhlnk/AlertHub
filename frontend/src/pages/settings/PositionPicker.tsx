// Выпадающий список должностей TMS: поиск по названию, можно выбрать несколько.
import { ChevronDownIcon, XIcon } from "lucide-react";
import { useId, useState } from "react";

import type { Position } from "../../api/console";
import { Badge } from "../../components/ui/badge";
import { Checkbox } from "../../components/ui/checkbox";
import { Input } from "../../components/ui/input";
import { cn } from "../../lib/utils";
import { findPositions, positionOptions, positionTitle, type PositionOption } from "./positions";

interface PositionPickerProps {
  positions: Position[] | null;
  selected: string[];
  onChange: (codes: string[]) => void;
}

export function PositionPicker({ positions, selected, onChange }: PositionPickerProps) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  const toggle = (code: string) =>
    onChange(selected.includes(code) ? selected.filter((item) => item !== code) : [...selected, code]);
  return (
    <div className="flex flex-col gap-2">
      <button
        type="button"
        aria-label="Должности в TMS"
        aria-expanded={open}
        aria-controls={listId}
        onClick={() => setOpen(!open)}
        className="flex h-9 w-full cursor-pointer items-center justify-between rounded-md border border-input bg-card px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50"
      >
        <span className={cn(selected.length === 0 && "text-muted-foreground")}>
          {selected.length === 0 ? "Выберите должности" : `Выбрано: ${selected.length}`}
        </span>
        <ChevronDownIcon aria-hidden className={cn("size-4 text-muted-foreground", open && "rotate-180")} />
      </button>
      {open && (
        <PositionList
          id={listId}
          options={positionOptions(positions, selected)}
          selected={selected}
          onToggle={toggle}
        />
      )}
      {selected.length > 0 && (
        <ul aria-label="Выбранные должности" className="flex flex-wrap gap-1.5">
          {selected.map((code) => (
            <li key={code}>
              <Badge variant="neutral" className="gap-1 pr-1">
                {positionTitle(positions, code)}
                <button
                  type="button"
                  aria-label={`Убрать: ${positionTitle(positions, code)}`}
                  onClick={() => toggle(code)}
                  className="cursor-pointer rounded p-0.5 hover:bg-foreground/10"
                >
                  <XIcon aria-hidden className="size-3" />
                </button>
              </Badge>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

interface PositionListProps {
  id: string;
  options: PositionOption[];
  selected: string[];
  onToggle: (code: string) => void;
}

function PositionList({ id, options, selected, onToggle }: PositionListProps) {
  const [text, setText] = useState("");
  const found = findPositions(options, text);
  return (
    <div id={id} className="rounded-md border bg-popover">
      <div className="border-b p-2">
        <Input
          type="search"
          autoFocus
          placeholder="Название или код"
          aria-label="Найти должность"
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
      </div>
      <ul className="max-h-60 overflow-y-auto p-1">
        {found.length === 0 && (
          <li className="px-2 py-3 text-sm text-muted-foreground">
            {options.length === 0
              ? "Должностей пока нет: они придут из TMS вместе с сотрудниками. Можно ввести код."
              : "Ничего не найдено"}
          </li>
        )}
        {found.map((item) => (
          <li key={item.code}>
            <label className="flex cursor-pointer items-center gap-2.5 rounded-sm px-2 py-1.5 text-sm hover:bg-accent">
              <Checkbox
                checked={selected.includes(item.code)}
                onCheckedChange={() => onToggle(item.code)}
                aria-label={item.title}
              />
              <span className="min-w-0 flex-1">{item.title}</span>
              <span className="shrink-0 text-xs text-muted-foreground">
                код {item.code} · {item.employees === 0 ? "никого" : `${item.employees} чел.`}
              </span>
            </label>
          </li>
        ))}
      </ul>
    </div>
  );
}
