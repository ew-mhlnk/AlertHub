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
