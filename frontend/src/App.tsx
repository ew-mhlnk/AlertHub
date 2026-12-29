// Корень консоли: публичные страницы (ссылка реакции, возврат из SSO), вход и каркас с разделами.
// Переходы — через history API, без библиотеки роутера.
import { ShieldOffIcon } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";

import { fetchReactionLink, postLinkReaction } from "./api/client";
import { createOidcSession, type ConsoleUser } from "./auth/session";
import { useEffectiveUser } from "./auth/useEffectiveUser";
import { Button } from "./components/ui/button";
import { AppShell } from "./components/layout/AppShell";
import { EmptyState, Loading } from "./components/ListState";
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
  const [tokenUser, setUser] = useState<ConsoleUser | null | undefined>(undefined);
  const user = useEffectiveUser(session, tokenUser);
  const [path, setPath] = useState(window.location.pathname);
  const navigate = useCallback((target: string) => {
    window.history.pushState(null, "", target);
    // Параметры (?tab=…) читает сама страница, для выбора страницы нужен только путь.
    setPath(window.location.pathname);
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
  if (user.roles.length === 0) {
    return (
      <EmptyState icon={ShieldOffIcon} title="Нет доступа к консоли">
        <p>
          Вход выполнен, но роли ещё не выданы. Попросите администратора открыть доступ в разделе «Доступ к консоли».
        </p>
        <Button variant="outline" className="mt-4" onClick={() => void session.signOut()}>
          Выйти
        </Button>
      </EmptyState>
    );
  }
  return (
    <AppShell path={path} user={user} session={session} onNavigate={navigate}>
      <ConsolePage path={path} user={user} session={session} navigate={navigate} />
    </AppShell>
  );
}
