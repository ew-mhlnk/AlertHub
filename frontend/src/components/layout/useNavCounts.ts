// Счётчики в боковом меню: открытые критичные алерты и неразобранные сообщения очереди ошибок.
import { useEffect, useMemo, useState } from "react";

import { createAdminApi } from "../../api/admin";
import { createAlertsApi } from "../../api/alerts";
import type { ConsoleUser, ConsoleSession } from "../../auth/session";
import { linksFor } from "../adminLinks";
import { OPEN_ALERT_STATUSES } from "../alertLabels";
import { useAutoRefresh } from "../useAutoRefresh";

export interface NavCount {
  /** «3» или «50+», если есть ещё страницы. */
  text: string;
  hint: string;
}

/** Число по адресу раздела; нуля и неизвестного в меню нет. */
export type NavCounts = Record<string, NavCount | undefined>;

const ALERTS_PATH = "/alerts";
const DLQ_PATH = "/admin/dlq";

interface CountedPage {
  items: unknown[];
  next_cursor: string | null;
}

export function useNavCounts(session: ConsoleSession, user: ConsoleUser, path: string): NavCounts {
  const [counts, setCounts] = useState<NavCounts>({});
  const { startedAt } = useAutoRefresh();
  const alerts = useMemo(() => createAlertsApi(() => session.accessToken()), [session]);
  const admin = useMemo(() => createAdminApi(() => session.accessToken()), [session]);
  const seesDlq = linksFor(user.roles).some((link) => link.path === DLQ_PATH);
  useEffect(() => {
    let cancelled = false;
    // Если число прочитать не удалось, остаётся прежнее: меню — не место для сообщений об ошибках.
    const show = (link: string, hint: string, page: CountedPage) => {
      if (!cancelled) {
        setCounts((previous) => ({ ...previous, [link]: navCount(hint, page) }));
      }
    };
    alerts.scanAlerts({ statuses: OPEN_ALERT_STATUSES, severity: "critical" }, null).then(
      (response) => response.kind === "ok" && show(ALERTS_PATH, "Открытых критичных алертов", response.data),
      () => undefined,
    );
    if (seesDlq) {
      admin.listDlq("new", null).then(
        (response) => response.kind === "ok" && show(DLQ_PATH, "Сообщений ждут разбора", response.data),
        () => undefined,
      );
    }
    return () => {
      cancelled = true;
    };
    // path: после перехода между разделами числа сразу свежие.
  }, [alerts, admin, seesDlq, startedAt, path]);
  return counts;
}

export function navCount(hint: string, page: CountedPage): NavCount | undefined {
  const count = page.items.length;
  if (count === 0) {
    return undefined;
  }
  const text = `${count}${page.next_cursor === null ? "" : "+"}`;
  return { text, hint: `${hint}: ${text}` };
}
