// Сводки обзора из списка алертов: раскладка по часам и по важности. Только подсчёт для показа, без правил.
import type { AlertSummary } from "../../api/alerts";
import { SEVERITY_ORDER, type Severity } from "../../components/alertLabels";

export type SeverityCounts = Record<Severity, number>;

export interface HourBucket {
  /** Начало часа, мс от эпохи. */
  start: number;
  counts: SeverityCounts;
  total: number;
}

const HOUR = 3_600_000;

export function emptyCounts(): SeverityCounts {
  return { low: 0, medium: 0, high: 0, critical: 0 };
}

/** Неизвестная важность считается слабой, чтобы алерт не потерялся в сумме. */
export function severityOf(alert: AlertSummary): Severity {
  return (SEVERITY_ORDER as readonly string[]).includes(alert.severity) ? (alert.severity as Severity) : "low";
}

export function countBySeverity(alerts: AlertSummary[]): SeverityCounts {
  const counts = emptyCounts();
  for (const alert of alerts) {
    counts[severityOf(alert)] += 1;
  }
  return counts;
}

/** Последние `hours` часов по часам; последний столбец — текущий, ещё не закончившийся час. */
export function bucketByHour(alerts: AlertSummary[], now: number, hours = 24): HourBucket[] {
  const currentHour = Math.floor(now / HOUR) * HOUR;
  const first = currentHour - (hours - 1) * HOUR;
  const buckets: HourBucket[] = Array.from({ length: hours }, (_, index) => ({
    start: first + index * HOUR,
    counts: emptyCounts(),
    total: 0,
  }));
  for (const alert of alerts) {
    const index = Math.floor((Date.parse(alert.triggered_at) - first) / HOUR);
    const bucket = buckets[index];
    if (bucket !== undefined) {
      bucket.counts[severityOf(alert)] += 1;
      bucket.total += 1;
    }
  }
  return buckets;
}

/** Сначала самые важные, внутри одной важности — у кого раньше выходит срок ответа; без срока — ниже, новые сверху. */
export function byUrgency(alerts: AlertSummary[]): AlertSummary[] {
  const rank = (alert: AlertSummary) => SEVERITY_ORDER.indexOf(severityOf(alert));
  const due = (alert: AlertSummary) =>
    alert.response_deadline ? Date.parse(alert.response_deadline.due_at) : Number.MAX_SAFE_INTEGER;
  return [...alerts].sort(
    (left, right) =>
      rank(right) - rank(left) || due(left) - due(right) || right.triggered_at.localeCompare(left.triggered_at),
  );
}

/** Начало часа в локальном времени браузера: «14:00». */
export function hourLabel(start: number): string {
  return new Date(start).toLocaleTimeString("ru-RU", {
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** «5 мин», «3 ч», «2 дн» — сколько прошло с момента срабатывания. */
export function ageLabel(triggeredAt: string, now: number): string {
  const minutes = Math.max(0, Math.round((now - Date.parse(triggeredAt)) / 60_000));
  if (minutes < 60) {
    return `${minutes} мин`;
  }
  const hours = Math.floor(minutes / 60);
  return hours < 48 ? `${hours} ч` : `${Math.floor(hours / 24)} дн`;
}

/** Верх оси графика: чётное число не меньше максимума, чтобы середина шкалы тоже была целой. */
export function axisMax(max: number): number {
  const step = 10 ** Math.max(0, Math.floor(Math.log10(Math.max(max, 1))) - 1) * 2;
  return Math.max(4, Math.ceil(max / step) * step);
}
