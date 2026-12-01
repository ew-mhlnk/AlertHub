// Роли пользователей консоли из токена OIDC (AGENTS 4, п. 21). Права всё равно проверяет API.
export const CONSOLE_ROLES = ["viewer", "operator", "admin", "auditor"] as const;
export type ConsoleRole = (typeof CONSOLE_ROLES)[number];

/** Названия ролей для людей. */
export const ROLE_LABELS: Record<ConsoleRole, string> = {
  viewer: "Наблюдатель",
  operator: "Оператор",
  admin: "Администратор",
  auditor: "Аудитор",
};

function isConsoleRole(value: unknown): value is ConsoleRole {
  return typeof value === "string" && (CONSOLE_ROLES as readonly string[]).includes(value);
}

/** Достаёт известные роли из claim roles; неизвестные значения отбрасываются. */
export function rolesFromClaims(claims: Record<string, unknown>): ConsoleRole[] {
  const rawRoles = claims["roles"];
  if (!Array.isArray(rawRoles)) {
    return [];
  }
  return rawRoles.filter(isConsoleRole);
}
