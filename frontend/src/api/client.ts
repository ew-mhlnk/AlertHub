// Клиент публичного API. Типы — только из src/api/schema.d.ts, сгенерированного из contracts/openapi.yaml.
// Консоль — обычный клиент /api/v1, закрытых эндпоинтов для неё нет (AGENTS 1).
import type { components } from "./schema";

export type HealthReady = components["schemas"]["HealthReady"];

/** Состояние сервиса. 503 — тоже валидный ответ с тем же телом: какая-то зависимость недоступна. */
export async function fetchHealthReady(): Promise<HealthReady> {
  const response = await fetch("/health/ready", { headers: { Accept: "application/json" } });
  if (response.status !== 200 && response.status !== 503) {
    throw new Error(`Неожиданный ответ /health/ready: ${response.status}`);
  }
  return (await response.json()) as HealthReady;
}

export type ReactionKind = components["schemas"]["ReactionKind"];
export type ReactionLinkCard = components["schemas"]["ReactionLinkCard"];
export type ReactionResult = components["schemas"]["ReactionResult"];
export type ReactionLinkResult = components["schemas"]["ReactionLinkResult"];
type ApiError = components["schemas"]["Error"];

/** Итог запроса по ссылке: данные, «ссылки нет», «ссылка использована или истекла» или иная ошибка. */
export type LinkResponse<T> =
  | { kind: "ok"; data: T }
  | { kind: "not_found" }
  | { kind: "gone" }
  | { kind: "error"; message: string };

async function linkResponse<T>(response: Response): Promise<LinkResponse<T>> {
  if (response.ok) {
    return { kind: "ok", data: (await response.json()) as T };
  }
  if (response.status === 404) {
    return { kind: "not_found" };
  }
  if (response.status === 410) {
    return { kind: "gone" };
  }
  const body = (await response.json().catch(() => null)) as ApiError | null;
  return { kind: "error", message: body?.message ?? `Ошибка ${response.status}` };
}

/** Карточка алерта по ссылке. GET ничего не меняет и токен не тратит (FR-34; AGENTS 4, п. 17). */
export async function fetchReactionLink(token: string): Promise<LinkResponse<ReactionLinkCard>> {
  const response = await fetch(`/api/v1/reaction-links/${encodeURIComponent(token)}`, {
    headers: { Accept: "application/json" },
  });
  return linkResponse<ReactionLinkCard>(response);
}

/** Подтверждение реакции кнопкой: тратит одноразовый токен. */
export async function postLinkReaction(
  token: string,
  reaction: ReactionKind,
): Promise<LinkResponse<ReactionLinkResult>> {
  const body: components["schemas"]["ReactionLinkReactionRequest"] = { reaction };
  const response = await fetch(`/api/v1/reaction-links/${encodeURIComponent(token)}/reactions`, {
    method: "POST",
    headers: { Accept: "application/json", "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return linkResponse<ReactionLinkResult>(response);
}
