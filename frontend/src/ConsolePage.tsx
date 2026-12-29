// Выбор страницы консоли по адресу. Кнопки изменений показываются только ролям, которым API их разрешит.
import { FileQuestionIcon } from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";

import { createAdminApi, type AdminApi } from "./api/admin";
import { createAlertsApi, type AlertsApi } from "./api/alerts";
import { fetchHealthReady } from "./api/client";
import type { ConsoleRole } from "./auth/roles";
import type { ConsoleSession, ConsoleUser } from "./auth/session";
import { EmptyState } from "./components/ListState";
import { AccessPage } from "./pages/access/AccessPage";
import { AlertCardPage } from "./pages/alert-card/AlertCardPage";
import { AlertsPage } from "./pages/alerts/AlertsPage";
import { ApiClientsPage } from "./pages/api-clients/ApiClientsPage";
import { ChannelsPage } from "./pages/channels/ChannelsPage";
import { ApiReferencePage } from "./pages/developers/ApiReferencePage";
import { DirectoriesPage } from "./pages/directories/DirectoriesPage";
import { DlqPage } from "./pages/dlq/DlqPage";
import { EmployeesPage } from "./pages/employees/EmployeesPage";
import { HomePage } from "./pages/home/HomePage";
import { ServicePage } from "./pages/service/ServicePage";
import { AlertTypesPage } from "./pages/settings/AlertTypesPage";
import { DocumentsPage } from "./pages/settings/DocumentsPage";
import { DutyPage } from "./pages/settings/DutyPage";
import { RecipientsPage } from "./pages/settings/RecipientsPage";
import { RolesPage } from "./pages/settings/RolesPage";
import { TemplatesPage } from "./pages/settings/TemplatesPage";
import { ThresholdsPage } from "./pages/settings/ThresholdsPage";
import { WorkingHoursPage } from "./pages/settings/WorkingHoursPage";
import { WebhooksPage } from "./pages/webhooks/WebhooksPage";

const ALERT_CARD_PATH = /^\/alerts\/([0-9a-f-]{36})$/;

interface ConsolePageProps {
  path: string;
  user: ConsoleUser;
  session: ConsoleSession;
  navigate: (path: string) => void;
}

interface RouteContext {
  admin: AdminApi;
  alerts: AlertsApi;
  has: (role: ConsoleRole) => boolean;
  session: ConsoleSession;
  navigate: (path: string) => void;
  openAlert: (alertId: string) => void;
}

/** Админские страницы: «можно менять» только у администратора, остальные смотрят. */
const ROUTES: Record<string, (context: RouteContext) => ReactNode> = {
  "/": ({ session, alerts, navigate }) => (
    <HomePage
      session={session}
      loadHealth={fetchHealthReady}
      alertsApi={alerts}
      onOpenAlerts={() => navigate("/alerts")}
      onNavigate={navigate}
    />
  ),
  "/alerts": ({ alerts, openAlert }) => <AlertsPage api={alerts} onOpen={openAlert} />,
  "/settings/recipients": ({ admin, has }) => <RecipientsPage api={admin} canEdit={has("admin")} />,
  "/settings/roles": ({ admin, has }) => <RolesPage api={admin} canEdit={has("admin")} />,
  "/settings/duty": ({ admin, has }) => <DutyPage api={admin} canEdit={has("admin")} />,
  "/settings/working-hours": ({ admin, has }) => <WorkingHoursPage api={admin} canEdit={has("admin")} />,
  "/settings/documents": ({ admin, has }) => <DocumentsPage api={admin} canEdit={has("admin")} />,
  "/settings/templates": ({ admin, has }) => <TemplatesPage api={admin} canEdit={has("admin")} />,
  "/settings/alert-types": ({ admin, has }) => <AlertTypesPage api={admin} canEdit={has("admin")} />,
  "/settings/thresholds": ({ admin, has }) => <ThresholdsPage api={admin} canEdit={has("admin")} />,
  "/people/employees": ({ admin, has }) => <EmployeesPage api={admin} canEdit={has("admin")} />,
  "/people/access": ({ admin, has }) => <AccessPage api={admin} canEdit={has("admin")} />,
  "/system/channels": ({ admin, has }) => <ChannelsPage api={admin} canTest={has("admin") || has("operator")} />,
  "/system/service": ({ admin, has }) => <ServicePage api={admin} canEdit={has("admin")} />,
  "/dev/api": () => <ApiReferencePage />,
  "/admin/directories": ({ admin, has }) => <DirectoriesPage api={admin} canEdit={has("admin")} />,
  "/admin/dlq": ({ admin, has }) => <DlqPage api={admin} canResolve={has("operator")} />,
  "/admin/api-clients": ({ admin, has }) => <ApiClientsPage api={admin} canManage={has("admin")} />,
  "/admin/webhooks": ({ admin }) => <WebhooksPage api={admin} />,
};

export function ConsolePage({ path, user, session, navigate }: ConsolePageProps) {
  const alerts = useMemo(() => createAlertsApi(() => session.accessToken()), [session]);
  const admin = useMemo(() => createAdminApi(() => session.accessToken()), [session]);
  const has = (role: ConsoleRole) => user.roles.includes(role);

  // Вкладка и фильтры списка, из которого открыли карточку: «Все алерты» возвращает к ним же.
  const [listSearch, setListSearch] = useState("");
  const openAlert = (id: string) => {
    setListSearch(window.location.search);
    navigate(`/alerts/${id}`);
  };

  const alertId = ALERT_CARD_PATH.exec(path)?.[1];
  if (alertId !== undefined) {
    return (
      <AlertCardPage
        key={alertId}
        api={alerts}
        alertId={alertId}
        canOperate={has("operator")}
        onBack={() => navigate(`/alerts${listSearch}`)}
      />
    );
  }
  const route = ROUTES[path];
  if (route === undefined) {
    return <EmptyState icon={FileQuestionIcon} title="Страница не найдена" />;
  }
  return route({ admin, alerts, has, session, navigate, openAlert });
}
