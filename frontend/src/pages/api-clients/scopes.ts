// Права клиентов API с пояснениями для людей (x-scope в contracts/openapi.yaml).
import type { ApiClientScope } from "../../api/admin";

export const SCOPES: { value: ApiClientScope; label: string }[] = [
  { value: "events:write", label: "Присылать события (PFT, TMS и другие системы)" },
  { value: "checks:write", label: "Проверять документы перед рейсом" },
  { value: "alerts:read", label: "Читать алерты своих сотрудников" },
  { value: "alerts:read:own", label: "Показывать сотруднику его алерты (личный кабинет)" },
  { value: "alerts:read:all", label: "Читать все алерты" },
  { value: "alerts:close", label: "Закрывать алерты вручную" },
  { value: "reactions:write", label: "Отправлять реакции сотрудников" },
  { value: "webhooks:manage", label: "Управлять подписками webhooks" },
  { value: "directories:manage", label: "Читать и менять справочники" },
  { value: "units:manage", label: "Переводить трекеры в обслуживание" },
  { value: "ops:manage", label: "Разбирать очередь ошибок и повторять уведомления" },
  { value: "api_clients:manage", label: "Выдавать ключи другим клиентам" },
];

export const IDENTITY_SYSTEMS = [
  { value: "tms", label: "TMS" },
  { value: "truckoffice", label: "TruckOffice" },
  { value: "telegram", label: "Telegram" },
  { value: "viber", label: "Viber" },
  { value: "email", label: "Почта" },
] as const;
