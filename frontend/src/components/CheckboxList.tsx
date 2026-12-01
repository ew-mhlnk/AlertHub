// Список галочек с подписями: права клиента, события подписки, каналы.
import { Checkbox } from "./ui/checkbox";

interface CheckboxListProps<Value extends string> {
  options: readonly { value: Value; label: string }[];
  selected: readonly Value[];
  onChange: (selected: Value[]) => void;
  /** Показывать технический код рядом с подписью (для разработчиков). */
  showCode?: boolean;
  columns?: 1 | 2;
}

export function CheckboxList<Value extends string>(props: CheckboxListProps<Value>) {
  const { options, selected, onChange, showCode = false, columns = 1 } = props;
  const toggle = (value: Value) =>
    onChange(selected.includes(value) ? selected.filter((item) => item !== value) : [...selected, value]);
  return (
    <div className={columns === 2 ? "grid gap-2 sm:grid-cols-2" : "grid gap-2"}>
      {options.map((option) => (
        <label key={option.value} className="flex cursor-pointer items-start gap-2.5 rounded-md p-1 text-sm hover:bg-muted/60">
          <Checkbox
            className="mt-0.5"
            checked={selected.includes(option.value)}
            onCheckedChange={() => toggle(option.value)}
            aria-label={option.label}
          />
          <span>
            {option.label}
            {showCode && <span className="block font-mono text-xs text-muted-foreground">{option.value}</span>}
          </span>
        </label>
      ))}
    </div>
  );
}
