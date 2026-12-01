// Имена сотрудников по их ID для таблиц настроек (справочники хранят только ID).
import { useEffect, useState } from "react";

import type { ConsoleApi } from "../../api/console";

export function useEmployeeNames(api: ConsoleApi, ids: string[]): Map<string, string> {
  const [names, setNames] = useState<Map<string, string>>(new Map());
  const key = [...new Set(ids)].sort().join(",");
  useEffect(() => {
    if (key === "") {
      return;
    }
    let cancelled = false;
    void api.listEmployees({ ids: key.split(","), query: "", cursor: null }).then((response) => {
      if (!cancelled && response.kind === "ok") {
        setNames(new Map(response.data.items.map((employee) => [employee.id, employee.full_name ?? "без имени"])));
      }
    });
    return () => {
      cancelled = true;
    };
  }, [api, key]);
  return names;
}
