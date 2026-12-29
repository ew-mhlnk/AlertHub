// Чтение алертов консолью: список с фильтрами, карточка, журнал (ТЗ 7.1). Консоль — обычный клиент /api/v1:
// запрос идёт с токеном входа (Authorization: Bearer), права по роли проверяет API (AGENTS 4, п. 21).
import { apiRequest, type ApiResponse } from "./http";
import { sortParams, type Sort } from "../components/sorting";
import type { components, operations } from "./schema";

export type AlertPage = components["schemas"]["AlertPage"];
/** Строка списка алертов. */
export type AlertSummary = AlertPage["items"][number];
export type AlertDetails = components["schemas"]["AlertDetails"];
export type Assignment = components["schemas"]["Assignment"];
export type TimelineEntry = components["schemas"]["TimelineEntry"];
export type TimelinePage = components["schemas"]["TimelinePage"];
export type AlertStatus = components["schemas"]["AlertStatus"];
export type AlertCategory = components["schemas"]["AlertCategory"];
export type AlertEvidence = components["schemas"]["AlertEvidence"];
export type EvidenceNorm = components["schemas"]["EvidenceNorm"];
export type EvidencePoint = AlertEvidence["points"][number];
export type EvidencePosition = components["schemas"]["EvidencePosition"];
export type ResponseDeadline = components["schemas"]["ResponseDeadline"];
export type RecipientRole = components["schemas"]["RecipientRole"];
type ApiError = components["schemas"]["Error"];

export type AlertSortField = NonNullable<NonNullable<operations["listAlerts"]["parameters"]["query"]>["sort"]>;

/** Фильтры и порядок списка; пустая строка или пустой список — фильтра нет. */
export interface AlertFilter {
  statuses: AlertStatus[];
  categories: AlertCategory[];
  type_code: string;
  tms_trip_id: string;
  tms_order_id: string;
  unit_id: string;
  severity: components["schemas"]["Severity"] | "";
  /** UTC, ISO 8601: сработали не раньше и строго до. */
  triggered_from: string;
  triggered_to: string;
  /** null — от новых к старым. */
  sort: Sort<AlertSortField> | null;
}

/** Выборка для обзора и счётчиков: статусы, группы, важность и/или начало периода (ТЗ 7.1). */
export interface AlertScan {
  statuses?: AlertStatus[];
  categories?: AlertCategory[];
  severity?: components["schemas"]["Severity"];
  /** UTC, ISO 8601; алерты, сработавшие начиная с этого момента. */
  triggeredFrom?: string;
}

/** Итог запроса: данные или ошибка с понятным текстом (401 — войти заново, 403 — нет прав). */
export type ApiResult<T> = { kind: "ok"; data: T } | { kind: "error"; status: number; message: string };

/** То, что нужно страницам алертов от API. Интерфейс позволяет подменять API в тестах. */
export interface AlertsApi {
  listAlerts(filter: AlertFilter, cursor: string | null): Promise<ApiResult<AlertPage>>;
  /** Крупные страницы (по 200) для сводок обзора. */
  scanAlerts(scan: AlertScan, cursor: string | null): Promise<ApiResult<AlertPage>>;
  getAlert(alertId: string): Promise<ApiResult<AlertDetails>>;
  /** Показания для графика, норма и место срабатывания. */
  getEvidence(alertId: string): Promise<ApiResult<AlertEvidence>>;
  getTimeline(alertId: string, cursor: string | null): Promise<ApiResult<TimelinePage>>;
  /** Ручное закрытие с причиной (оператор). */
  closeAlert(alertId: string, reason: string): Promise<ApiResponse<AlertDetails>>;
  /** Повторить уведомление получателю (оператор). */
  resendNotification(alertId: string, assignmentId: string, reason: string): Promise<ApiResponse<unknown>>;
}

const PAGE_SIZE = "50";
/** Максимум limit по контракту (components.parameters.Limit). */
const SCAN_PAGE_SIZE = "200";

const SIGN_IN_AGAIN = "Сессия входа истекла — войдите заново";

const ERROR_TEXT: Record<number, string> = {
  401: SIGN_IN_AGAIN,
  403: "Недостаточно прав для просмотра алертов",
  404: "Алерт не найден",
};

async function result<T>(response: Response): Promise<ApiResult<T>> {
  if (response.ok) {
    return { kind: "ok", data: (await response.json()) as T };
  }
  const body = (await response.json().catch(() => null)) as ApiError | null;
  const message = ERROR_TEXT[response.status] ?? body?.message ?? `Ошибка ${response.status}`;
  return { kind: "error", status: response.status, message };
}

function query(values: Record<string, string | null>): string {
  const params = new URLSearchParams();
  for (const [name, value] of Object.entries(values)) {
    if (value !== null && value.trim() !== "") {
      params.set(name, value.trim());
    }
  }
  return params.toString();
}

/** API алертов с токеном текущей сессии; accessToken вызывается на каждый запрос (токен мог обновиться). */
export function createAlertsApi(accessToken: () => Promise<string | null>): AlertsApi {
  async function get<T>(path: string): Promise<ApiResult<T>> {
    const token = await accessToken();
    if (token === null) {
      return { kind: "error", status: 401, message: SIGN_IN_AGAIN };
    }
    const headers = { Accept: "application/json", Authorization: `Bearer ${token}` };
    return result<T>(await fetch(path, { headers }));
  }
  return {
    listAlerts: ({ statuses, categories, sort, ...filter }, cursor) =>
      get<AlertPage>(
        `/api/v1/alerts?${query({
          ...filter,
          ...sortParams(sort),
          status: statuses.join(","),
          category: categories.join(","),
          cursor,
          limit: PAGE_SIZE,
        })}`,
      ),
    scanAlerts: ({ statuses, categories, severity, triggeredFrom }, cursor) =>
      get<AlertPage>(
        `/api/v1/alerts?${query({
          status: statuses?.join(",") ?? null,
          category: categories?.join(",") ?? null,
          severity: severity ?? null,
          triggered_from: triggeredFrom ?? null,
          cursor,
          limit: SCAN_PAGE_SIZE,
        })}`,
      ),
    getAlert: (alertId) => get<AlertDetails>(`/api/v1/alerts/${encodeURIComponent(alertId)}`),
    getEvidence: (alertId) => get<AlertEvidence>(`/api/v1/alerts/${encodeURIComponent(alertId)}/evidence`),
    getTimeline: (alertId, cursor) =>
      get<TimelinePage>(
        `/api/v1/alerts/${encodeURIComponent(alertId)}/timeline?${query({ cursor, limit: PAGE_SIZE })}`,
      ),
    closeAlert: (alertId, reason) =>
      apiRequest(accessToken, `/api/v1/alerts/${encodeURIComponent(alertId)}/close`, {
        method: "POST",
        body: { reason },
      }),
    resendNotification: (alertId, assignmentId, reason) =>
      apiRequest(
        accessToken,
        `/api/v1/alerts/${encodeURIComponent(alertId)}/assignments/${encodeURIComponent(assignmentId)}/resend`,
        { method: "POST", body: { reason } },
      ),
  };
}
