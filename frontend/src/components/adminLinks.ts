// Разделы администрирования и роли, которым они открыты (x-console-roles в contracts/openapi.yaml).
// Скрытая кнопка — только удобство: права всё равно проверяет API (AGENTS 4, п. 21).
import type { ConsoleRole } from "../auth/roles";

export interface AdminLink {
  path: string;
  label: string;
  roles: ConsoleRole[];
}

export const ADMIN_LINKS: AdminLink[] = [
  {
    path: "/admin/directories",
    label: "Справочники",
    roles: ["admin", "auditor"],
  },
  {
    path: "/admin/dlq",
    label: "Очередь ошибок (DLQ)",
    roles: ["operator", "auditor"],
  },
  {
    path: "/admin/api-clients",
    label: "Клиенты API",
    roles: ["admin", "auditor"],
  },
  { path: "/admin/webhooks", label: "Подписки webhooks", roles: ["admin"] },
];

/** Разделы, доступные хотя бы одной из ролей пользователя. */
export function linksFor(roles: ConsoleRole[]): AdminLink[] {
  return ADMIN_LINKS.filter((link) => link.roles.some((role) => roles.includes(role)));
}
