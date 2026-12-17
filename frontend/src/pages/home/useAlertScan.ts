// Читает выборку алертов для сводки обзора: страницы по 200, но не больше maxPages, чтобы обзор не тянул архив.
import { useEffect, useState } from "react";

import type { AlertScan, AlertsApi, AlertSummary } from "../../api/alerts";

export interface AlertScanState {
  items: AlertSummary[];
  /** true — алертов больше, чем прочитано: сводка показывает нижнюю границу. */
  truncated: boolean;
  loading: boolean;
  error: string | null;
}

/** scan должен быть стабильным (useMemo): новая выборка читается заново. */
export function useAlertScan(api: AlertsApi, scan: AlertScan, maxPages = 5): AlertScanState {
  const [state, setState] = useState<AlertScanState>({
    items: [],
    truncated: false,
    loading: true,
    error: null,
  });

  useEffect(() => {
    let cancelled = false;
    async function run() {
      const items: AlertSummary[] = [];
      let cursor: string | null = null;
      for (let page = 0; page < maxPages; page += 1) {
        const response = await api.scanAlerts(scan, cursor);
        if (cancelled) {
          return;
        }
        if (response.kind === "error") {
          setState({
            items: [],
            truncated: false,
            loading: false,
            error: response.message,
          });
          return;
        }
        items.push(...response.data.items);
        cursor = response.data.next_cursor;
        if (cursor === null) {
          break;
        }
      }
      setState({
        items,
        truncated: cursor !== null,
        loading: false,
        error: null,
      });
    }
    void run();
    return () => {
      cancelled = true;
    };
  }, [api, scan, maxPages]);

  return state;
}
