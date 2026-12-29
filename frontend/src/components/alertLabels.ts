// Русские названия статусов, важности и событий журнала для страниц алертов. Без бизнес-логики.
import type { AlertCategory, AlertStatus } from "../api/alerts";
import type { BadgeVariant } from "./ui/badge";

export const ALERT_STATUS_LABELS: Record<AlertStatus, string> = {
  created: "Создан",
  notified: "Уведомлены",
  acknowledged: "Принят",
  escalated: "Эскалирован",
  resolved: "Закрыт",
  auto_resolved: "Закрыт автоматически",
};

export const SEVERITY_LABELS: Record<string, string> = {
  low: "Низкая",
  medium: "Средняя",
  high: "Высокая",
  critical: "Критичная",
};

/** Важность от слабой к сильной: порядок слоёв в графиках и легенде. */
export const SEVERITY_ORDER = ["low", "medium", "high", "critical"] as const;
export type Severity = (typeof SEVERITY_ORDER)[number];

/** Цвет шкалы «нагрева» для метки и графиков (токены --sev-* в index.css). */
export const SEVERITY_SWATCH: Record<string, string> = {
  low: "bg-sev-low",
  medium: "bg-sev-medium",
  high: "bg-sev-high",
  critical: "bg-sev-critical",
};

/** Группы типов алертов в порядке показа: сначала то, что угрожает грузу. Группа типа приходит из API. */
export const CATEGORY_ORDER: AlertCategory[] = ["cargo", "documents", "order", "link", "service"];

/** На что реагируют круглосуточно: вкладка «Горят сейчас» и такой же блок обзора. */
export const HOT_CATEGORIES: AlertCategory[] = ["cargo", "link"];

export const CATEGORY_LABELS: Record<AlertCategory, string> = {
  cargo: "Груз и безопасность рейса",
  documents: "Документы рейса",
  order: "Заполнение заказа",
  link: "Связь и датчики",
  service: "Служебные",
};

/** Короткие названия ролей для цепочки эскалации. */
const ROLE_SHORT_LABELS: Record<string, string> = {
  driver: "Водитель",
  manager: "Менеджер",
  dispatcher: "Диспетчер",
  security: "Безопасность",
  tech: "Техслужба",
  admin: "Администратор",
};

/** Роль коротко. Добавленная в справочник роль берёт название оттуда (titles), а где справочника нет — показывается кодом. */
export function roleShortLabel(role: string, titles: Record<string, string> = {}): string {
  return ROLE_SHORT_LABELS[role] ?? titles[role] ?? role;
}

export const ASSIGNMENT_STATUS_LABELS: Record<string, string> = {
  pending: "Ждём реакции",
  timed_out: "Не ответил вовремя",
  acknowledged: "Принял",
  in_progress: "В работе",
  resolved: "Решил",
  reassigned: "Передал другому",
  rejected: "Отклонил",
};

export const TIMELINE_EVENT_LABELS: Record<string, string> = {
  created: "Алерт создан",
  notified: "Уведомление отправлено",
  acknowledged: "Принят",
  escalated: "Эскалация на следующий уровень",
  resolved_by_policy: "Закрыт по политике закрытия",
  auto_resolved: "Закрыт автоматически",
  closed_manually: "Закрыт вручную",
  violation_repeated: "Нарушение повторилось",
  order_cancelled: "Заказ отменён",
  trip_cancelled: "Рейс отменён",
  cause_fixed: "Закрыт: данные в TMS исправлены",
  reaction: "Реакция получателя",
  no_recipients: "Нет получателей",
  delivery_failed: "Уведомление не доставлено",
  sla_expired: "Истёк срок реакции",
  level_added: "Добавлен уровень получателей",
  escalation_exhausted: "Эскалация исчерпана",
};

/** Только часы и минуты; если это не сегодня — с датой. */
export function formatClock(value: string | number, now: number): string {
  const date = new Date(value);
  const time = date.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" });
  const sameDay = date.toDateString() === new Date(now).toDateString();
  return sameDay ? time : `${date.toLocaleDateString("ru-RU", { day: "2-digit", month: "2-digit" })} ${time}`;
}

/** Время UTC из API — в локальном времени браузера пользователя. */
export function formatTime(value: string | null | undefined): string {
  return value ? new Date(value).toLocaleString("ru-RU") : "—";
}

/** Статусы, при которых алерт ещё не закрыт (по ALERT_STATUS_LABELS из контракта). */
export const OPEN_ALERT_STATUSES: AlertStatus[] = ["created", "notified", "acknowledged", "escalated"];
export const CLOSED_ALERT_STATUSES: AlertStatus[] = ["resolved", "auto_resolved"];

/** Цвет метки статуса алерта: открытые — тревожные, закрытые — спокойные. */
export const ALERT_STATUS_VARIANTS: Record<AlertStatus, BadgeVariant> = {
  created: "warning",
  notified: "warning",
  acknowledged: "default",
  escalated: "danger",
  resolved: "success",
  auto_resolved: "neutral",
};

export const ASSIGNMENT_STATUS_VARIANTS: Record<string, BadgeVariant> = {
  pending: "warning",
  timed_out: "danger",
  acknowledged: "default",
  in_progress: "default",
  resolved: "success",
  reassigned: "neutral",
  rejected: "neutral",
};

/** Группа типа для фильтра и подписей, пока алерт не прочитан; у самого алерта группа приходит из API. */
export function defaultCategory(code: string): AlertCategory {
  if (code === "FR-5" || code === "FR-6") {
    return "documents";
  }
  if (["FR-7", "FR-8", "FR-9", "FR-10"].includes(code)) {
    return "link";
  }
  if (["TECH-TRIP-TEMP", "TECH-TRIP-DATES", "TECH-TRIP-POINT"].includes(code)) {
    return "order";
  }
  return code.startsWith("FR-") ? "cargo" : "service";
}

/** Названия типов алертов по умолчанию (как в справочнике alert_types); неизвестный тип показывается кодом. */
export const ALERT_TYPE_TITLES: Record<string, string> = {
  "FR-1": "Температура в камере вне диапазона",
  "FR-1a": "Неверный setpoint",
  "FR-1b": "Неверный режим установки",
  "FR-1c": "Камера выключена",
  "FR-2": "Дверь открыта вне геозоны",
  "FR-3": "Тревожная кнопка",
  "FR-4": "Сигнализация груза",
  "FR-5": "Документ просрочен",
  "FR-6": "Документ истекает",
  "FR-7": "Нет связи с PFT",
  "FR-8": "Трекер молчит",
  "FR-9": "Датчик молчит",
  "FR-10": "Неверное время на трекере",
  "TECH-DOCS": "Хранилище документов недоступно",
  "TECH-GAP": "Дозапрос пропущенных сообщений не удался",
  "TECH-DLQ": "Сообщение попало в очередь ошибок",
  "TECH-DELIVERY": "Уведомление не доставлено",
  "TECH-EMPLOYEE": "Сотрудник без табельного номера или с дублем",
  "TECH-TRIP-UNIT": "Рейс без трекера",
  "TECH-TRIP-TEMP": "В заказе нет режима или диапазона температуры",
  "TECH-TRIP-DATES": "В заказе нет даты загрузки или выгрузки",
  "TECH-TRIP-POINT": "У точки загрузки или выгрузки нет координат",
};

export function alertTypeTitle(code: string): string {
  return ALERT_TYPE_TITLES[code] ?? code;
}
