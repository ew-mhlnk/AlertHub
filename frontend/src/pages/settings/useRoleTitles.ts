// Названия ролей из справочника recipient_roles: роль можно добавить без правки кода.
import { useEffect, useState } from "react";

import type { AdminApi } from "../../api/admin";
import type { RecipientRoleRecord } from "./model";

/** «Код → название» в порядке справочника. Пока справочник не прочитан, словарь пустой. */
export function useRoleTitles(api: AdminApi): Record<string, string> {
  const [titles, setTitles] = useState<Record<string, string>>({});
  useEffect(() => {
    let cancelled = false;
    void api.getDirectory("recipient_roles").then((response) => {
      if (!cancelled && response.kind === "ok") {
        const roles = response.data.items as unknown as RecipientRoleRecord[];
        setTitles(Object.fromEntries(roles.map((role) => [role.code, role.title])));
      }
    });
    return () => {
      cancelled = true;
    };
  }, [api]);
  return titles;
}

/** Все роли и текущая: если справочник ещё не прочитан, выбранное значение не пропадает. */
export function withCurrent(titles: Record<string, string>, role: string): Record<string, string> {
  return role in titles ? titles : { ...titles, [role]: role };
}
