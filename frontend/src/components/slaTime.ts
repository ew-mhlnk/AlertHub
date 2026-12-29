// Подписи срока ответа. Сам срок приходит из API (response_deadline), здесь только показ.
import type { ResponseDeadline } from "../api/alerts";

export type SlaTone = "calm" | "soon" | "overdue";

/** Меньше этой доли срока — пора торопиться: полоска жёлтая. */
const SOON_SHARE = 1 / 3;

export interface SlaView {
  tone: SlaTone;
  /** «осталось 4 мин» или «просрочен на 12 мин». */
  label: string;
  /** Какая часть срока осталась, от 0 до 1; у просроченного полоска полная. */
  share: number;
}

export function slaView(deadline: ResponseDeadline, now: number): SlaView {
  const leftMs = Date.parse(deadline.due_at) - now;
  if (leftMs <= 0) {
    return { tone: "overdue", label: overdueLabel(-leftMs), share: 1 };
  }
  const share = deadline.sla_sec > 0 ? Math.min(1, leftMs / (deadline.sla_sec * 1000)) : 0;
  const label = leftMs < 60_000 ? "меньше минуты" : `осталось ${spanLabel(leftMs)}`;
  return { tone: share <= SOON_SHARE ? "soon" : "calm", label, share };
}

function overdueLabel(ms: number): string {
  return ms < 60_000 ? "срок вышел" : `просрочен на ${spanLabel(ms)}`;
}

/** «4 мин», «1 ч 20 мин», «3 дн 4 ч»: не больше двух единиц. */
export function spanLabel(ms: number): string {
  const minutes = Math.floor(ms / 60_000);
  const hours = Math.floor(minutes / 60);
  const days = Math.floor(hours / 24);
  const parts =
    days > 0
      ? [`${days} дн`, hours % 24 && `${hours % 24} ч`]
      : [hours > 0 && `${hours} ч`, (minutes % 60 || hours === 0) && `${minutes % 60} мин`];
  return parts.filter(Boolean).join(" ");
}
