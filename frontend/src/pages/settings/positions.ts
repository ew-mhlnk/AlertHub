// Должности TMS для ролей: в справочнике хранятся коды, а человек выбирает и читает названия.
import { useEffect, useState } from "react";

import type { ConsoleApi, Position } from "../../api/console";

export interface PositionOption {
  code: string;
  title: string;
  /** Сколько сотрудников сейчас работает на этой должности. */
  employees: number;
}

/** null — ещё не прочитаны или не прочитались: тогда вместо названий видны коды. */
export function usePositions(api: ConsoleApi): Position[] | null {
  const [positions, setPositions] = useState<Position[] | null>(null);
  useEffect(() => {
    let cancelled = false;
    void api.listPositions().then((response) => {
      if (!cancelled && response.kind === "ok") {
        setPositions(response.data.items);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [api]);
  return positions;
}

export function positionTitle(positions: Position[] | null, code: string): string {
  return positions?.find((item) => item.code === code)?.title ?? `Должность ${code}`;
}

/** Все должности и уже выбранные коды, на которых сейчас никто не работает: выбор не должен пропадать. */
export function positionOptions(positions: Position[] | null, selected: string[]): PositionOption[] {
  const known = (positions ?? []).map(({ code, employees }) => ({
    code,
    title: positionTitle(positions, code),
    employees,
  }));
  const codes = new Set(known.map((item) => item.code));
  const missing = selected
    .filter((code) => !codes.has(code))
    .map((code) => ({ code, title: positionTitle(positions, code), employees: 0 }));
  return [...missing, ...known];
}

/** Поиск по названию или точному коду. Незнакомый числовой код можно добавить: на должность ещё никого не взяли. */
export function findPositions(options: PositionOption[], text: string): PositionOption[] {
  const needle = text.trim().toLowerCase();
  if (needle === "") {
    return options;
  }
  const found = options.filter((item) => item.code === needle || item.title.toLowerCase().includes(needle));
  const isNew = /^\d+$/.test(needle) && !options.some((item) => item.code === needle);
  return isNew ? [...found, { code: needle, title: `Должность ${needle}`, employees: 0 }] : found;
}
