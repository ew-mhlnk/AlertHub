// Уровни эскалации карточки: те, до кого алерт уже дошёл, и следующие из матрицы. Только раскладка для показа.
import type { AlertDetails, Assignment, RecipientRole } from "../../api/alerts";
import type { StepTone } from "../../components/EscalationSteps";
import { formatClock, ROLE_SHORT_LABELS } from "../../components/alertLabels";

export interface ReachedLevel {
  level: number;
  title: string;
  tone: StepTone;
  note: string;
  assignments: Assignment[];
}

export interface NextLevel {
  level: number;
  title: string;
  note: string;
}

const ANSWERED = ["acknowledged", "in_progress", "resolved"];

export function reachedLevels(alert: AlertDetails, closed: boolean): ReachedLevel[] {
  return groupByLevel(alert.assignments).map(([level, assignments]) => ({
    level,
    title: rolesTitle(
      assignments.map((item) => item.role ?? null),
      level,
    ),
    ...levelState(assignments, closed),
    assignments,
  }));
}

function levelState(assignments: Assignment[], closed: boolean): Pick<ReachedLevel, "tone" | "note"> {
  const has = (...statuses: string[]) => assignments.some((item) => statuses.includes(item.status));
  if (has("pending") && !closed) {
    return { tone: "waiting", note: "ждём ответа" };
  }
  if (has(...ANSWERED)) {
    return { tone: "done", note: "ответил" };
  }
  if (has("timed_out")) {
    return { tone: "missed", note: "не ответил вовремя" };
  }
  if (has("rejected")) {
    return { tone: "missed", note: "отказался" };
  }
  return { tone: "idle", note: "ответ не понадобился" };
}

/** Когда подключатся следующие уровни, если никто так и не ответит: сроки складываются по цепочке. */
export function nextLevels(alert: AlertDetails, now: number): NextLevel[] {
  const deadline = alert.response_deadline;
  let at = deadline ? Date.parse(deadline.due_at) : null;
  return groupByLevel(alert.next_levels ?? []).map(([level, rules]) => {
    const note =
      at === null
        ? "не понадобится, если алерт решат"
        : at <= now
          ? "подключается"
          : `подключится в ${formatClock(at, now)}`;
    if (at !== null) {
      at = Math.max(at, now) + Math.min(...rules.map((rule) => rule.sla_sec)) * 1000;
    }
    return {
      level,
      title: rolesTitle(
        rules.map((rule) => rule.role),
        level,
      ),
      note,
    };
  });
}

function groupByLevel<Item extends { level: number }>(items: Item[]): [number, Item[]][] {
  const levels = new Map<number, Item[]>();
  for (const item of items) {
    levels.set(item.level, [...(levels.get(item.level) ?? []), item]);
  }
  return [...levels.entries()].sort(([left], [right]) => left - right);
}

function rolesTitle(roles: (RecipientRole | null)[], level: number): string {
  const names = [...new Set(roles.flatMap((role) => (role === null ? [] : [ROLE_SHORT_LABELS[role]])))];
  return names.length > 0 ? names.join(", ") : `Уровень ${level}`;
}
