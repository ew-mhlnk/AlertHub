// Разделы консоли для бокового меню и роли, которым они открыты (x-console-roles в contracts/openapi.yaml).
// Скрытый пункт — только удобство: права всё равно проверяет API (AGENTS 4, п. 21).
import {
  BellRingIcon,
  BookOpenIcon,
  CalendarClockIcon,
  Clock3Icon,
  FileCheck2Icon,
  FileCode2Icon,
  InboxIcon,
  KeyRoundIcon,
  LayoutDashboardIcon,
  ListChecksIcon,
  MessageSquareTextIcon,
  RadioTowerIcon,
  SendIcon,
  ShieldCheckIcon,
  SlidersHorizontalIcon,
  TagsIcon,
  UserRoundCogIcon,
  UsersIcon,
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

export const NAV_GROUPS = ["Уведомления", "Люди и доступ", "Система", "Для разработчиков"] as const;

const SETTINGS_READERS: ConsoleRole[] = ["admin", "auditor"];
const STAFF: ConsoleRole[] = ["admin", "auditor", "operator"];
const link = (path: string, label: string, roles: readonly ConsoleRole[], icon: LucideIcon): AdminLink => ({
  path,
  label,
  roles,
  icon,
});
const inGroup = (group: (typeof NAV_GROUPS)[number], links: AdminLink[]) => links.map((item) => ({ ...item, group }));

export const ADMIN_LINKS: AdminLink[] = [
  link("/", "Обзор", CONSOLE_ROLES, LayoutDashboardIcon),
  link("/alerts", "Алерты", CONSOLE_ROLES, BellRingIcon),
  ...inGroup("Уведомления", [
    link("/settings/recipients", "Кто получает", SETTINGS_READERS, ListChecksIcon),
    link("/settings/roles", "Роли", SETTINGS_READERS, UserRoundCogIcon),
    link("/settings/duty", "Дежурные", SETTINGS_READERS, CalendarClockIcon),
    link("/settings/working-hours", "Рабочие часы", SETTINGS_READERS, Clock3Icon),
    link("/settings/documents", "Документы", SETTINGS_READERS, FileCheck2Icon),
    link("/settings/templates", "Шаблоны сообщений", SETTINGS_READERS, MessageSquareTextIcon),
    link("/settings/alert-types", "Типы алертов", SETTINGS_READERS, TagsIcon),
    link("/settings/thresholds", "Молчание трекеров", SETTINGS_READERS, RadioTowerIcon),
  ]),
  ...inGroup("Люди и доступ", [
    link("/people/employees", "Сотрудники", STAFF, UsersIcon),
    link("/people/access", "Доступ к консоли", SETTINGS_READERS, ShieldCheckIcon),
  ]),
  ...inGroup("Система", [
    link("/system/channels", "Каналы", STAFF, SendIcon),
    link("/system/service", "Настройки сервиса", SETTINGS_READERS, SlidersHorizontalIcon),
  ]),
  ...inGroup("Для разработчиков", [
    link("/dev/api", "Справочник API", CONSOLE_ROLES, FileCode2Icon),
    link("/admin/api-clients", "Клиенты API", SETTINGS_READERS, KeyRoundIcon),
    link("/admin/webhooks", "Webhooks", ["admin"], WebhookIcon),
    link("/admin/dlq", "Очередь ошибок", ["operator", "auditor"], InboxIcon),
    link("/admin/directories", "Справочники (JSON)", SETTINGS_READERS, BookOpenIcon),
  ]),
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
