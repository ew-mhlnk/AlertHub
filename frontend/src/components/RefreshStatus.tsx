// «Обновлено 12 с назад» и кнопка «Обновить» в шапке страницы. Если обновить не удалось, это видно сразу.
import { RefreshCwIcon } from "lucide-react";

import { Button } from "./ui/button";
import { spanLabel } from "./slaTime";
import { useNow } from "./useNow";
import { cn } from "../lib/utils";

interface RefreshStatusProps {
  /** Когда прочитаны самые старые данные на экране; null — ещё не прочитаны. */
  loadedAt: number | null;
  stale: boolean;
  onRefresh: () => void;
}

export function RefreshStatus({ loadedAt, stale, onRefresh }: RefreshStatusProps) {
  const now = useNow(1000);
  return (
    <>
      {loadedAt !== null && (
        <span
          data-testid="refreshed"
          className={cn("text-sm whitespace-nowrap", stale ? "text-destructive" : "text-muted-foreground")}
        >
          {stale ? `Не удалось обновить, данные получены ${ago(loadedAt, now)}` : `обновлено ${ago(loadedAt, now)}`}
        </span>
      )}
      <Button variant="outline" size="sm" onClick={onRefresh}>
        <RefreshCwIcon /> Обновить
      </Button>
    </>
  );
}

function ago(loadedAt: number, now: number): string {
  const ms = Math.max(0, now - loadedAt);
  if (ms < 2000) {
    return "только что";
  }
  return `${ms < 60_000 ? `${Math.floor(ms / 1000)} с` : spanLabel(ms)} назад`;
}
