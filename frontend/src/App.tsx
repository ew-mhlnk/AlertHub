// Корень консоли: публичные страницы (ссылка реакции, возврат из SSO), вход и каркас с разделами.
// Переходы — через history API, без библиотеки роутера.
import { useCallback, useEffect, useMemo, useState } from "react";

import { fetchReactionLink, postLinkReaction } from "./api/client";
import { createOidcSession, type ConsoleUser } from "./auth/session";
import { AppShell } from "./components/layout/AppShell";
import { Loading } from "./components/ListState";
import { ConsolePage } from "./ConsolePage";
import { LoginCallbackPage } from "./pages/login-callback/LoginCallbackPage";
import { LoginScreen } from "./pages/login/LoginScreen";
import { ReactionLinkPage, type ReactionLinkApi } from "./pages/reaction-link/ReactionLinkPage";

const REACTION_LINK_PATH = /^\/r\/([A-Za-z0-9_-]{16,128})$/;
const reactionLinkApi: ReactionLinkApi = {
  loadCard: fetchReactionLink,
  react: postLinkReaction,
};

export function App() {
  const session = useMemo(() => createOidcSession(), []);
  const [user, setUser] = useState<ConsoleUser | null | undefined>(undefined);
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
    void session.currentUser().then(setUser);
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
  if (user === undefined) {
    return <Loading />;
  }
  if (user === null) {
    return <LoginScreen session={session} />;
  }
  return (
    <AppShell path={path} user={user} session={session} onNavigate={navigate}>
      <ConsolePage path={path} user={user} session={session} navigate={navigate} />
    </AppShell>
  );
}
