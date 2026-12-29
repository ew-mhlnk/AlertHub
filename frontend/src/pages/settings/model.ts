// Записи справочников настроек (contracts/directories.schema.json) и подписи к ним для людей.
import type { AlertCategory } from "../../api/alerts";
import type { EscalationStep } from "../../components/EscalationSteps";
import { CATEGORY_ORDER, defaultCategory, roleShortLabel } from "../../components/alertLabels";

export type Channel = "mail" | "viber" | "telegram" | "truckoffice" | "cabinet" | "webhook";
export type Severity = "low" | "medium" | "high" | "critical";

export interface AlertTypeRecord {
  code: string;
  category?: AlertCategory;
  title: string;
  default_severity: Severity;
  trigger_delay_sec: number;
  auto_resolve_window_sec: number;
  closing_policy: "all_required" | "any";
  auto_resolvable: boolean;
  late_policy?: "escalate_normally" | "notify_without_escalation" | "auto_resolve_with_report";
  dedup_template: string;
  evidence_before_sec?: number;
  rule_settings?: Record<string, unknown>;
  active?: boolean;
  digest_allowed?: boolean;
  notify_all_levels?: boolean;
  urgent?: boolean;
  office_hours?: boolean;
}

/** Роль получателя. У водителя и менеджера должностей нет: их берём из рейса или заказа. */
export interface RecipientRoleRecord {
  code: string;
  title: string;
  position_codes?: string[];
}

export interface RecipientRuleRecord {
  alert_type_code: string;
  level: number;
  role: string;
  sla_sec: number;
  reaction_required: boolean;
  channels: Channel[];
  fallback_channel?: Channel | null;
}

export interface TemplateRecord {
  alert_type_code?: string | null;
  purpose?: "alert" | "silent_resolve" | "digest";
  channel: Channel;
  locale?: string;
  subject?: string | null;
  body: string;
}

export interface ThresholdRecord {
  subject?: "tracker" | "sensor";
  context: "in_trip" | "off_trip";
  level: number;
  silence_sec: number;
  role: string;
}

export interface ParameterRecord {
  key: string;
  value: unknown;
  description: string;
}

export interface DutyShift {
  weekdays: number[];
  from: string;
  to: string;
}

export interface RoleAssignmentRecord {
  role: string;
  employee_id: string;
  branch?: string | null;
  duty_schedule?: { timezone: string; shifts: DutyShift[] } | null;
  valid_from?: string | null;
  valid_to?: string | null;
}

export const CHANNELS: { value: Channel; label: string }[] = [
  { value: "truckoffice", label: "TruckOffice" },
  { value: "telegram", label: "Telegram" },
  { value: "viber", label: "Viber" },
  { value: "mail", label: "Почта" },
  { value: "cabinet", label: "Личный кабинет" },
  { value: "webhook", label: "Webhook" },
];

export const CHANNEL_LABELS = Object.fromEntries(CHANNELS.map((item) => [item.value, item.label])) as Record<
  Channel,
  string
>;

/** Роли рейса и заказа: кто это, решает TMS, поэтому дежурных и должностей у них нет. */
export const TRIP_ROLES = ["driver", "manager"];
/** Роли, без которых Alert Hub не работает: удалить их нельзя. */
export const REQUIRED_ROLES = [...TRIP_ROLES, "admin"];

export const SEVERITY_OPTIONS: { value: Severity; label: string }[] = [
  { value: "low", label: "Низкая" },
  { value: "medium", label: "Средняя" },
  { value: "high", label: "Высокая" },
  { value: "critical", label: "Критичная" },
];

/** Секунды справочника в минутах для формы (и обратно). */
export const toMinutes = (seconds: number): number => Math.round((seconds / 60) * 10) / 10;
export const toSeconds = (minutes: number): number => Math.max(0, Math.round(minutes * 60));

/** «90 мин» → «1 ч 30 мин», чтобы в сводке было по-человечески. */
export function formatDuration(seconds: number): string {
  if (seconds === 0) {
    return "сразу";
  }
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const minutes = Math.round((seconds % 3600) / 60);
  const parts = [days && `${days} дн`, hours && `${hours} ч`, minutes && `${minutes} мин`].filter(Boolean);
  return parts.length > 0 ? parts.join(" ") : `${seconds} с`;
}

/** Короткая цепочка «сразу → через 15 мин → через 30 мин»: через сколько алерт дойдёт до каждого уровня. */
export function escalationPlan(
  rules: RecipientRuleRecord[],
  allAtOnce: boolean,
  titles: Record<string, string>,
): (EscalationStep & { role: string })[] {
  let afterSec = 0;
  return [...new Set(rules.map((rule) => rule.level))]
    .sort((left, right) => left - right)
    .map((level) => {
      const own = rules.filter((rule) => rule.level === level);
      const note = allAtOnce || afterSec === 0 ? "сразу" : `через ${formatDuration(afterSec)}, если не ответили`;
      afterSec += Math.min(...own.map((rule) => rule.sla_sec));
      const title = own.map((rule) => roleShortLabel(rule.role, titles)).join(", ");
      return { level, role: own[0]?.role ?? "", title, tone: "level", note };
    });
}

/** Типы по группам в порядке показа; пустых групп нет. */
export function groupTypes(types: AlertTypeRecord[]): [AlertCategory, AlertTypeRecord[]][] {
  return CATEGORY_ORDER.map((category): [AlertCategory, AlertTypeRecord[]] => [
    category,
    types.filter((type) => (type.category ?? defaultCategory(type.code)) === category),
  ]).filter(([, items]) => items.length > 0);
}
