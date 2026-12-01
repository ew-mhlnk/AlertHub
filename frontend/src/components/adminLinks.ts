// Разделы консоли для бокового меню и роли, которым они открыты (x-console-roles в contracts/openapi.yaml).
// Скрытый пункт — только удобство: права всё равно проверяет API (AGENTS 4, п. 21).
import {
  BellRingIcon,
  BookOpenIcon,
  InboxIcon,
  KeyRoundIcon,
  LayoutDashboardIcon,
  WebhookIcon,
  type LucideIcon,
} from "lucide-react";

import { CONSOLE_ROLES, type ConsoleRole } from "../auth/roles";

export interface AdminLink {
  path: string;
  label: string;
  roles: readonly ConsoleRole[];
  icon: LucideIcon;
  /** Группа в боковом меню; без группы — верхний блок. */
  group?: string;
}

export const NAV_GROUPS = ["Для разработчиков"] as const;

export const ADMIN_LINKS: AdminLink[] = [
  { path: "/", label: "Обзор", roles: CONSOLE_ROLES, icon: LayoutDashboardIcon },
  { path: "/alerts", label: "Алерты", roles: CONSOLE_ROLES, icon: BellRingIcon },
  {
    path: "/admin/api-clients",
    label: "Клиенты API",
    roles: ["admin", "auditor"],
    icon: KeyRoundIcon,
    group: "Для разработчиков",
  },
  { path: "/admin/webhooks", label: "Webhooks", roles: ["admin"], icon: WebhookIcon, group: "Для разработчиков" },
  {
    path: "/admin/dlq",
    label: "Очередь ошибок",
    roles: ["operator", "auditor"],
    icon: InboxIcon,
    group: "Для разработчиков",
  },
  {
    path: "/admin/directories",
    label: "Справочники (JSON)",
    roles: ["admin", "auditor"],
    icon: BookOpenIcon,
    group: "Для разработчиков",
  },
];

/** Разделы, доступные хотя бы одной из ролей пользователя. */
export function linksFor(roles: ConsoleRole[]): AdminLink[] {
  return ADMIN_LINKS.filter((link) => link.roles.some((role) => roles.includes(role)));
}

/** Пункт меню, к которому относится адрес: /alerts/123 подсвечивает «Алерты». */
export function activeLink(path: string): AdminLink | undefined {
  const matches = ADMIN_LINKS.filter((link) => (link.path === "/" ? path === "/" : path.startsWith(link.path)));
  return matches.sort((left, right) => right.path.length - left.path.length)[0];
}
