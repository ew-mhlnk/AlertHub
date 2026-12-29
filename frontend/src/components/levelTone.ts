// Цвет уровня эскалации: чем дальше по цепочке, тем плотнее. Одинаков в цепочке и в карточках уровней под ней.
interface LevelTone {
  /** Кружок с номером. */
  circle: string;
  /** Подложка шага или шапки карточки. */
  surface: string;
}

const TONES: LevelTone[] = [
  { circle: "bg-primary/20 text-primary", surface: "bg-primary/4 border-primary/25" },
  { circle: "bg-primary/50 text-foreground", surface: "bg-primary/10 border-primary/45" },
  { circle: "bg-primary text-primary-foreground", surface: "bg-primary/18 border-primary/70" },
];

/** Уровни после третьего выглядят как третий: их различает номер. */
export function levelTone(level: number): LevelTone {
  return TONES[Math.min(level, TONES.length - 1)] as LevelTone;
}
