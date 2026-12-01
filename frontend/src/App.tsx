// Корень консоли: выбирает страницу по адресу. Переходы — через history API, без библиотеки роутера.
import { useCallback, useEffect, useMemo, useState } from "react";

import { createAdminApi } from "./api/admin";
import { createAlertsApi } from "./api/alerts";
import { fetchHealthReady, fetchReactionLink, postLinkReaction } from "./api/client";
import type { ConsoleRole } from "./auth/roles";
import { createOidcSession } from "./auth/session";
import { AlertCardPage } from "./pages/alert-card/AlertCardPage";
import { AlertsPage } from "./pages/alerts/AlertsPage";
import { ApiClientsPage } from "./pages/api-clients/ApiClientsPage";
import { DirectoriesPage } from "./pages/directories/DirectoriesPage";
import { DlqPage } from "./pages/dlq/DlqPage";
import { HomePage } from "./pages/home/HomePage";
import { LoginCallbackPage } from "./pages/login-callback/LoginCallbackPage";
import { ReactionLinkPage, type ReactionLinkApi } from "./pages/reaction-link/ReactionLinkPage";
import { WebhooksPage } from "./pages/webhooks/WebhooksPage";

const REACTION_LINK_PATH = /^\/r\/([A-Za-z0-9_-]{16,128})$/;
const ALERT_CARD_PATH = /^\/alerts\/([0-9a-f-]{36})$/;
const reactionLinkApi: ReactionLinkApi = {
  loadCard: fetchReactionLink,
  react: postLinkReaction,
};

export function App() {
  const session = useMemo(() => createOidcSession(), []);
  const alertsApi = useMemo(() => createAlertsApi(() => session.accessToken()), [session]);
  const adminApi = useMemo(() => createAdminApi(() => session.accessToken()), [session]);
  const [roles, setRoles] = useState<ConsoleRole[]>([]);
  const [path, setPath] = useState(window.location.pathname);
  const navigate = useCallback((target: string) => {
    window.history.pushState(null, "", target);
    setPath(target);
  }, []);
  const goHome = useCallback(() => {
    window.history.replaceState(null, "", "/");
    setPath("/");
  }, []);
  useEffect(() => {
    void session.currentUser().then((user) => setRoles(user?.roles ?? []));
  }, [session, path]);
  useEffect(() => {
    const onPopState = () => setPath(window.location.pathname);
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  // Страница реакции по ссылке открывается без входа: доступ даёт сам одноразовый токен (FR-34).
  const reactionToken = REACTION_LINK_PATH.exec(path)?.[1];
  if (reactionToken !== undefined) {
    return <ReactionLinkPage token={reactionToken} api={reactionLinkApi} />;
  }
  if (path === "/auth/callback") {
    return <LoginCallbackPage session={session} onDone={goHome} />;
  }
  if (path === "/alerts") {
    return <AlertsPage api={alertsApi} onOpen={(alertId) => navigate(`/alerts/${alertId}`)} />;
  }
  const adminPage = renderAdminPage(path, adminApi, roles);
  if (adminPage !== null) {
    return (
      <>
        <p>
          <button onClick={() => navigate("/")}>← Главная</button>
        </p>
        {adminPage}
      </>
    );
  }
  const alertId = ALERT_CARD_PATH.exec(path)?.[1];
  if (alertId !== undefined) {
    return <AlertCardPage api={alertsApi} alertId={alertId} onBack={() => navigate("/alerts")} />;
  }
  return (
    <HomePage
      session={session}
      loadHealth={fetchHealthReady}
      onOpenAlerts={() => navigate("/alerts")}
      onNavigate={navigate}
    />
  );
}

/** Разделы администрирования; кнопки изменений показываются только ролям, которым API их разрешит. */
function renderAdminPage(path: string, api: ReturnType<typeof createAdminApi>, roles: ConsoleRole[]) {
  switch (path) {
    case "/admin/directories":
      return <DirectoriesPage api={api} canEdit={roles.includes("admin")} />;
    case "/admin/dlq":
      return <DlqPage api={api} canResolve={roles.includes("operator")} />;
    case "/admin/api-clients":
      return <ApiClientsPage api={api} canManage={roles.includes("admin")} />;
    case "/admin/webhooks":
      return <WebhooksPage api={api} />;
    default:
      return null;
  }
}
