// Корень консоли: выбирает страницу по адресу. Роутер добавим, когда страниц станет больше.
import { useCallback, useMemo, useState } from "react";

import { fetchHealthReady, fetchReactionLink, postLinkReaction } from "./api/client";
import { createOidcSession } from "./auth/session";
import { HomePage } from "./pages/home/HomePage";
import { LoginCallbackPage } from "./pages/login-callback/LoginCallbackPage";
import { ReactionLinkPage, type ReactionLinkApi } from "./pages/reaction-link/ReactionLinkPage";

const REACTION_LINK_PATH = /^\/r\/([A-Za-z0-9_-]{16,128})$/;
const reactionLinkApi: ReactionLinkApi = { loadCard: fetchReactionLink, react: postLinkReaction };

export function App() {
  const session = useMemo(() => createOidcSession(), []);
  const [path, setPath] = useState(window.location.pathname);
  const goHome = useCallback(() => {
    window.history.replaceState(null, "", "/");
    setPath("/");
  }, []);

  // Страница реакции по ссылке открывается без входа: доступ даёт сам одноразовый токен (FR-34).
  const reactionToken = REACTION_LINK_PATH.exec(path)?.[1];
  if (reactionToken !== undefined) {
    return <ReactionLinkPage token={reactionToken} api={reactionLinkApi} />;
  }
  if (path === "/auth/callback") {
    return <LoginCallbackPage session={session} onDone={goHome} />;
  }
  return <HomePage session={session} loadHealth={fetchHealthReady} />;
}
