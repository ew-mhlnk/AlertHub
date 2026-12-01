// Выбор страницы консоли по адресу. Кнопки изменений показываются только ролям, которым API их разрешит.
import { FileQuestionIcon } from "lucide-react";
import { useMemo } from "react";

import { createAdminApi } from "./api/admin";
import { createAlertsApi } from "./api/alerts";
import { fetchHealthReady } from "./api/client";
import type { ConsoleSession, ConsoleUser } from "./auth/session";
import { EmptyState } from "./components/ListState";
import { AlertCardPage } from "./pages/alert-card/AlertCardPage";
import { AlertsPage } from "./pages/alerts/AlertsPage";
import { ApiClientsPage } from "./pages/api-clients/ApiClientsPage";
import { DirectoriesPage } from "./pages/directories/DirectoriesPage";
import { DlqPage } from "./pages/dlq/DlqPage";
import { HomePage } from "./pages/home/HomePage";
import { WebhooksPage } from "./pages/webhooks/WebhooksPage";

const ALERT_CARD_PATH = /^\/alerts\/([0-9a-f-]{36})$/;

interface ConsolePageProps {
  path: string;
  user: ConsoleUser;
  session: ConsoleSession;
  navigate: (path: string) => void;
}

export function ConsolePage({ path, user, session, navigate }: ConsolePageProps) {
  const alertsApi = useMemo(() => createAlertsApi(() => session.accessToken()), [session]);
  const adminApi = useMemo(() => createAdminApi(() => session.accessToken()), [session]);
  const has = (role: ConsoleUser["roles"][number]) => user.roles.includes(role);

  const alertId = ALERT_CARD_PATH.exec(path)?.[1];
  if (alertId !== undefined) {
    return (
      <AlertCardPage
        api={alertsApi}
        alertId={alertId}
        canOperate={has("operator")}
        onBack={() => navigate("/alerts")}
      />
    );
  }
  switch (path) {
    case "/":
      return (
        <HomePage
          session={session}
          loadHealth={fetchHealthReady}
          alertsApi={alertsApi}
          onOpenAlerts={() => navigate("/alerts")}
          onNavigate={navigate}
        />
      );
    case "/alerts":
      return <AlertsPage api={alertsApi} onOpen={(id) => navigate(`/alerts/${id}`)} />;
    case "/admin/directories":
      return <DirectoriesPage api={adminApi} canEdit={has("admin")} />;
    case "/admin/dlq":
      return <DlqPage api={adminApi} canResolve={has("operator")} />;
    case "/admin/api-clients":
      return <ApiClientsPage api={adminApi} canManage={has("admin")} />;
    case "/admin/webhooks":
      return <WebhooksPage api={adminApi} />;
    default:
      return <EmptyState icon={FileQuestionIcon} title="Страница не найдена" />;
  }
}
