// Расчёт графика доказательств: шкалы, деления и подписи градусов. Без React, чтобы проверять тестами.
import type { EvidenceNorm, EvidencePoint } from "../../api/alerts";

export interface ChartScale {
  min: number;
  max: number;
  ticks: number[];
  from: number;
  to: number;
}

const STEPS = [1, 2, 5, 10, 20, 50];

/** Ось по градусам: в неё входят и норма, и все показания, деления целые, их не больше пяти. */
export function chartScale(points: EvidencePoint[], norm: EvidenceNorm): ChartScale {
  const values = points.map((point) => point.value);
  const low = Math.min(norm.low, ...values);
  const high = Math.max(norm.high, ...values);
  const pad = Math.max(1, (high - low) * 0.1);
  const step = STEPS.find((item) => (high - low + 2 * pad) / item <= 4) ?? 100;
  const min = Math.floor((low - pad) / step) * step;
  const max = Math.ceil((high + pad) / step) * step;
  const ticks = Array.from({ length: Math.round((max - min) / step) + 1 }, (_, index) => min + index * step);
  const times = points.map((point) => Date.parse(point.recorded_at));
  const from = Math.min(...times);
  const to = Math.max(...times);
  // Одно показание: раздвигаем шкалу времени, иначе делить пришлось бы на ноль.
  return from === to ? { min, max, ticks, from: from - 60_000, to: to + 60_000 } : { min, max, ticks, from, to };
}

/** «+6,2 °C», «−18 °C», «0 °C»: знак виден всегда. */
export function degrees(value: number): string {
  const rounded = Math.round(value * 10) / 10;
  const sign = rounded > 0 ? "+" : rounded < 0 ? "−" : "";
  return `${sign}${Math.abs(rounded).toLocaleString("ru-RU")} °C`;
}

export function isOutside(value: number, norm: EvidenceNorm): boolean {
  return value < norm.low || value > norm.high;
}

/** «выше нормы на 8,2 °C», «ниже нормы на 1 °C», «в норме». */
export function deviationLabel(value: number, norm: EvidenceNorm): string {
  if (!isOutside(value, norm)) {
    return "в норме";
  }
  const by = value > norm.high ? value - norm.high : norm.low - value;
  return `${value > norm.high ? "выше" : "ниже"} нормы на ${degrees(by).slice(1)}`;
}

/** Ряды по датчикам: в одной камере их может быть несколько. */
export function seriesBySensor(points: EvidencePoint[]): [string, EvidencePoint[]][] {
  const series = new Map<string, EvidencePoint[]>();
  for (const point of points) {
    series.set(point.sensor, [...(series.get(point.sensor) ?? []), point]);
  }
  return [...series.entries()];
}
