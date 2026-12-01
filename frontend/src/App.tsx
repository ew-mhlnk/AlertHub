// Корень консоли: выбирает страницу по адресу. Переходы — через history API, без библиотеки роутера.
import { useCallback, useEffect, useMemo, useState } from "react";

import { createAlertsApi } from "./api/alerts";
import { fetchHealthReady, fetchReactionLink, postLinkReaction } from "./api/client";
import { createOidcSession } from "./auth/session";
import { AlertCardPage } from "./pages/alert-card/AlertCardPage";
import { AlertsPage } from "./pages/alerts/AlertsPage";
import { HomePage } from "./pages/home/HomePage";
import { LoginCallbackPage } from "./pages/login-callback/LoginCallbackPage";
import { ReactionLinkPage, type ReactionLinkApi } from "./pages/reaction-link/ReactionLinkPage";

const REACTION_LINK_PATH = /^\/r\/([A-Za-z0-9_-]{16,128})$/;
const ALERT_CARD_PATH = /^\/alerts\/([0-9a-f-]{36})$/;
const reactionLinkApi: ReactionLinkApi = { loadCard: fetchReactionLink, react: postLinkReaction };

export function App() {
  const session = useMemo(() => createOidcSession(), []);
  const alertsApi = useMemo(() => createAlertsApi(() => session.accessToken()), [session]);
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
  const alertId = ALERT_CARD_PATH.exec(path)?.[1];
  if (alertId !== undefined) {
    return <AlertCardPage api={alertsApi} alertId={alertId} onBack={() => navigate("/alerts")} />;
  }
  return <HomePage session={session} loadHealth={fetchHealthReady} onOpenAlerts={() => navigate("/alerts")} />;
}
