// Обновление данных по таймеру. В скрытой вкладке запросы не идут; при возврате данные обновляются сразу.
import { useCallback, useEffect, useState } from "react";

export const REFRESH_INTERVAL_MS = 30_000;

export interface AutoRefresh {
  /** Время последнего запуска, мс от эпохи: новое значение — повод прочитать данные заново. */
  startedAt: number;
  refresh: () => void;
}

export function useAutoRefresh(intervalMs = REFRESH_INTERVAL_MS): AutoRefresh {
  const [startedAt, setStartedAt] = useState(() => Date.now());
  const refresh = useCallback(() => setStartedAt(Date.now()), []);
  useEffect(() => {
    const refreshVisible = () => {
      if (document.visibilityState === "visible") {
        refresh();
      }
    };
    const timer = window.setInterval(refreshVisible, intervalMs);
    document.addEventListener("visibilitychange", refreshVisible);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refreshVisible);
    };
  }, [intervalMs, refresh]);
  return { startedAt, refresh };
}
