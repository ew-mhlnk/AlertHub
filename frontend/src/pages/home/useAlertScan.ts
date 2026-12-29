// Читает выборку алертов для сводки обзора: страницы по 200, но не больше maxPages, чтобы обзор не тянул архив.
import { useEffect, useState } from "react";

import type { AlertScan, AlertsApi, AlertSummary, ApiResult } from "../../api/alerts";

export interface AlertScanState {
  items: AlertSummary[];
  /** true — алертов больше, чем прочитано: сводка показывает нижнюю границу. */
  truncated: boolean;
  loading: boolean;
  error: string | null;
  /** Когда данные прочитаны успешно, мс от эпохи; null — ещё ни разу. */
  loadedAt: number | null;
  /** Последнее обновление не удалось: на экране прежние данные. */
  stale: boolean;
}

const INITIAL: AlertScanState = {
  items: [],
  truncated: false,
  loading: true,
  error: null,
  loadedAt: null,
  stale: false,
};

type Scanned = Pick<AlertScanState, "items" | "truncated">;

async function readScan(api: AlertsApi, scan: AlertScan, maxPages: number): Promise<ApiResult<Scanned>> {
  const items: AlertSummary[] = [];
  let cursor: string | null = null;
  for (let page = 0; page < maxPages; page += 1) {
    const response = await api.scanAlerts(scan, cursor);
    if (response.kind === "error") {
      return response;
    }
    items.push(...response.data.items);
    cursor = response.data.next_cursor;
    if (cursor === null) {
      break;
    }
  }
  return { kind: "ok", data: { items, truncated: cursor !== null } };
}

/**
 * scan должен быть стабильным (useMemo): новая выборка читается заново. Пока она читается и если прочитать
 * не удалось, на экране остаются прежние данные: обзор не мигает и не пустеет из-за одного сбоя сети.
 */
export function useAlertScan(api: AlertsApi, scan: AlertScan, maxPages = 5): AlertScanState {
  const [state, setState] = useState<AlertScanState>(INITIAL);
  useEffect(() => {
    let cancelled = false;
    const fail = (message: string) =>
      setState((previous) =>
        previous.loadedAt === null ? { ...INITIAL, loading: false, error: message } : { ...previous, stale: true },
      );
    readScan(api, scan, maxPages).then(
      (response) => {
        if (cancelled) {
          return;
        }
        if (response.kind === "error") {
          fail(response.message);
          return;
        }
        setState({ ...response.data, loading: false, error: null, loadedAt: Date.now(), stale: false });
      },
      () => {
        if (!cancelled) {
          fail("Нет связи с сервером");
        }
      },
    );
    return () => {
      cancelled = true;
    };
  }, [api, scan, maxPages]);
  return state;
}
