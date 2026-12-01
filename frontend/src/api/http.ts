// Запросы консоли к /api/v1 с токеном входа (Authorization: Bearer). Права по роли проверяет API (AGENTS 4, п. 21).
// Ответ — данные или ошибка с понятным текстом; заголовки ответа нужны для ETag справочников.
import type { components } from "./schema";

import type { ApiResult } from "./alerts";

type ApiError = components["schemas"]["Error"];

/** Ошибка API с подробностями: например, список проблем справочника в details.problems. */
export type ApiFailure = {
  kind: "error";
  status: number;
  message: string;
  code?: string | undefined;
  problems?: string[] | undefined;
};

export type ApiResponse<T> = { kind: "ok"; data: T; etag: string | null } | ApiFailure;

const SIGN_IN_AGAIN = "Сессия входа истекла — войдите заново";

const ERROR_TEXT: Record<number, string> = {
  401: SIGN_IN_AGAIN,
  403: "Недостаточно прав для этого действия",
};

export type AccessToken = () => Promise<string | null>;

interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "DELETE";
  body?: unknown;
  headers?: Record<string, string>;
}

/** Запрос к API; body сериализуется в JSON. 204 даёт data = null. */
export async function apiRequest<T>(
  accessToken: AccessToken,
  path: string,
  options: RequestOptions = {},
): Promise<ApiResponse<T>> {
  const token = await accessToken();
  if (token === null) {
    return { kind: "error", status: 401, message: SIGN_IN_AGAIN };
  }
  const headers: Record<string, string> = {
    Accept: "application/json",
    Authorization: `Bearer ${token}`,
    ...options.headers,
  };
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (options.method === "POST") {
    // Повтор того же нажатия не выполнит действие дважды (NFR-2).
    headers["Idempotency-Key"] ??= crypto.randomUUID();
  }
  const response = await fetch(path, {
    method: options.method ?? "GET",
    headers,
    body: options.body === undefined ? null : JSON.stringify(options.body),
  });
  if (response.ok) {
    const data = response.status === 204 ? null : ((await response.json()) as T);
    return { kind: "ok", data: data as T, etag: response.headers.get("ETag") };
  }
  return failure(response);
}

async function failure(response: Response): Promise<ApiFailure> {
  const body = (await response.json().catch(() => null)) as ApiError | null;
  const details = body?.details as { problems?: unknown } | undefined;
  const problems = Array.isArray(details?.problems) ? details.problems.map(String) : undefined;
  const message = ERROR_TEXT[response.status] ?? body?.message ?? `Ошибка ${response.status}`;
  return {
    kind: "error",
    status: response.status,
    message,
    code: body?.code,
    problems,
  };
}

/** Страница списка в виде, который понимает usePagedList. */
export function asPage<T>(response: ApiResponse<T>): ApiResult<T> {
  return response.kind === "ok" ? { kind: "ok", data: response.data } : response;
}

/** Строка запроса без пустых значений. */
export function query(values: Record<string, string | null>): string {
  const params = new URLSearchParams();
  for (const [name, value] of Object.entries(values)) {
    if (value !== null && value.trim() !== "") {
      params.set(name, value.trim());
    }
  }
  return params.toString();
}
