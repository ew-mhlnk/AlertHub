// Строка состояния зависимости: «работает» или «недоступна». Без бизнес-логики.
import { cn } from "../lib/utils";

interface StatusBadgeProps {
  label: string;
  healthy: boolean;
}

export function StatusBadge({ label, healthy }: StatusBadgeProps) {
  return (
    <li className="flex flex-1 items-center justify-between gap-3 py-2">
      <span className="flex items-center gap-2">
        <span className={cn("size-2 rounded-full", healthy ? "bg-success" : "bg-destructive")} aria-hidden />
        {label}
      </span>
      <strong className={cn("text-xs font-medium", healthy ? "text-success" : "text-destructive")}>
        {healthy ? "работает" : "недоступна"}
      </strong>
    </li>
  );
}
