// Корень консоли: выбирает страницу по адресу. Роутер добавим, когда страниц станет больше (этап 2+).
import { useCallback, useMemo, useState } from "react";

import { fetchHealthReady } from "./api/client";
import { createOidcSession } from "./auth/session";
import { HomePage } from "./pages/home/HomePage";
import { LoginCallbackPage } from "./pages/login-callback/LoginCallbackPage";

export function App() {
  const session = useMemo(() => createOidcSession(), []);
  const [path, setPath] = useState(window.location.pathname);
  const goHome = useCallback(() => {
    window.history.replaceState(null, "", "/");
    setPath("/");
  }, []);

  if (path === "/auth/callback") {
    return <LoginCallbackPage session={session} onDone={goHome} />;
  }
  return <HomePage session={session} loadHealth={fetchHealthReady} />;
}
