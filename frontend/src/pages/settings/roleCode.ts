// Код новой роли из её названия: администратор вводит только «Бухгалтерия», а код нужен правилам и журналу.
import type { RecipientRoleRecord } from "./model";

const LATIN: Record<string, string> = {
  а: "a", б: "b", в: "v", г: "g", д: "d", е: "e", ё: "e", ж: "zh", з: "z", и: "i", й: "y", к: "k", л: "l", м: "m",
  н: "n", о: "o", п: "p", р: "r", с: "s", т: "t", у: "u", ф: "f", х: "h", ц: "ts", ч: "ch", ш: "sh", щ: "sch",
  ъ: "", ы: "y", ь: "", э: "e", ю: "yu", я: "ya",
};
const MAX_BASE = 28;

/** Латинский код по правилу контракта (^[a-z][a-z0-9_]{0,31}$), которого ещё нет среди ролей. */
export function roleCode(title: string, roles: RecipientRoleRecord[]): string {
  const latin = [...title.toLowerCase()].map((char) => LATIN[char] ?? char).join("");
  const base = latin.replace(/[^a-z0-9]+/g, "_").replace(/^[^a-z]+|_+$/g, "").slice(0, MAX_BASE) || "role";
  const taken = new Set(roles.map((role) => role.code));
  let code = base;
  for (let number = 2; taken.has(code); number += 1) {
    code = `${base}_${number}`;
  }
  return code;
}

/** «0, 7 29» → ["0", "7", "29"]: коды должностей TMS без повторов. */
export function parsePositions(text: string): string[] {
  return [...new Set(text.split(/[\s,;]+/).filter((code) => code !== ""))];
}
