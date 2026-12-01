// Роли консоли выдаются в самой консоли (раздел «Доступ к консоли»): после входа берём их из GET /api/v1/console/me.
// Если API недоступен, остаются роли из токена SSO: права всё равно проверяет API на каждом запросе.
import { useEffect, useState } from "react";

import { createConsoleApi } from "../api/console";
import type { ConsoleRole } from "./roles";
import type { ConsoleSession, ConsoleUser } from "./session";

/** undefined — ещё загружается, null — не вошёл. Роли спрашиваются один раз на вход, а не на каждый переход. */
export function useEffectiveUser(session: ConsoleSession, user: ConsoleUser | null | undefined) {
  const [roles, setRoles] = useState<{ name: string; roles: ConsoleRole[] } | null>(null);
  const name = user?.name ?? null;
  const tokenRoles = user?.roles.join(",") ?? "";
  useEffect(() => {
    if (name === null) {
      return;
    }
    let cancelled = false;
    void createConsoleApi(() => session.accessToken())
      .getConsoleProfile()
      .then((response) => {
        if (cancelled) {
          return;
        }
        if (response.kind === "ok") {
          setRoles({ name, roles: response.data.roles });
        } else {
          const fallback = tokenRoles === "" ? [] : (tokenRoles.split(",") as ConsoleRole[]);
          setRoles({ name, roles: response.status === 403 ? [] : fallback });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [session, name, tokenRoles]);
  if (!user) {
    return user;
  }
  return roles?.name === user.name ? { ...user, roles: roles.roles } : undefined;
}
