// Ячейка «Что случилось»: значок группы, название типа и, если нужно, код. Одна строка, длинное название обрезается.
import type { AlertSummary } from "../api/alerts";
import { alertTypeTitle, defaultCategory } from "./alertLabels";
import { CategoryIcon } from "./CategoryIcon";

interface AlertTitleProps {
  alert: AlertSummary;
  onOpen?: (alertId: string) => void;
  showCode?: boolean;
}

export function AlertTitle({ alert, onOpen, showCode = false }: AlertTitleProps) {
  const title = alertTypeTitle(alert.type_code);
  return (
    <span className="flex items-center gap-2">
      <CategoryIcon category={alert.category ?? defaultCategory(alert.type_code)} />
      <span className="truncate" title={title}>
        {onOpen ? (
          <a
            href={`/alerts/${alert.id}`}
            className="font-medium hover:underline"
            onClick={(event) => {
              event.stopPropagation();
              // Ctrl, Cmd и Shift оставляем браузеру: новая вкладка или окно.
              if (event.ctrlKey || event.metaKey || event.shiftKey) {
                return;
              }
              event.preventDefault();
              onOpen(alert.id);
            }}
          >
            {title}
          </a>
        ) : (
          <span className="font-medium">{title}</span>
        )}
        {showCode && <span className="ml-2 text-xs text-muted-foreground">{alert.type_code}</span>}
      </span>
    </span>
  );
}
