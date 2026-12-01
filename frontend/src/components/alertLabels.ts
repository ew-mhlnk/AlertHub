// Русские названия статусов, важности и событий журнала для страниц алертов. Без бизнес-логики.
import type { AlertStatus } from "../api/alerts";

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
  reaction: "Реакция получателя",
  no_recipients: "Нет получателей",
  delivery_failed: "Уведомление не доставлено",
  sla_expired: "Истёк срок реакции",
  level_added: "Добавлен уровень получателей",
  escalation_exhausted: "Эскалация исчерпана",
};

/** Время UTC из API — в локальном времени браузера пользователя. */
export function formatTime(value: string | null | undefined): string {
  return value ? new Date(value).toLocaleString("ru-RU") : "—";
}
