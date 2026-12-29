// График дежурства (role_assignments.duty_schedule): человеческое описание и значения по умолчанию.
import type { DutyShift, RoleAssignmentRecord } from "./model";

export const WEEKDAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];
/** Параметр с рабочими часами офиса: правится на своей странице, в общем списке параметров его нет. */
export const WORKING_HOURS_KEY = "working_hours";
export const DEFAULT_TIMEZONE = "Europe/Minsk";
export const DEFAULT_SHIFT: DutyShift = { weekdays: [1, 2, 3, 4, 5], from: "08:00", to: "20:00" };

function days(weekdays: number[]): string {
  const sorted = [...weekdays].sort((a, b) => a - b);
  if (sorted.length === 7) {
    return "каждый день";
  }
  const contiguous = sorted.every((day, index) => index === 0 || day === (sorted[index - 1] ?? 0) + 1);
  if (contiguous && sorted.length > 2) {
    return `${WEEKDAYS[(sorted[0] ?? 1) - 1]}–${WEEKDAYS[(sorted[sorted.length - 1] ?? 1) - 1]}`;
  }
  return sorted.map((day) => WEEKDAYS[day - 1]).join(", ");
}

function period(record: RoleAssignmentRecord): string {
  const from = record.valid_from ? `с ${new Date(record.valid_from).toLocaleDateString("ru-RU")}` : "";
  const to = record.valid_to ? `по ${new Date(record.valid_to).toLocaleDateString("ru-RU")}` : "";
  return [from, to].filter(Boolean).join(" ");
}

export function describeSchedule(record: RoleAssignmentRecord): string {
  const shifts = record.duty_schedule?.shifts ?? [];
  const text =
    shifts.length === 0 ? "всегда" : shifts.map((shift) => `${days(shift.weekdays)} ${shift.from}–${shift.to}`).join("; ");
  const limits = period(record);
  return limits ? `${text} (${limits})` : text;
}
