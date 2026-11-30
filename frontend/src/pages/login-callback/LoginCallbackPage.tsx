// Сюда SSO возвращает браузер после входа: обмениваем код на токены (PKCE) и уходим на главную.
import { useEffect, useRef, useState } from "react";

import type { ConsoleSession } from "../../auth/session";

interface LoginCallbackPageProps {
  session: ConsoleSession;
  onDone: () => void;
}

export function LoginCallbackPage({ session, onDone }: LoginCallbackPageProps) {
  const [failed, setFailed] = useState(false);
  // Код авторизации одноразовый: в режиме разработки React вызывает эффект дважды, второй обмен упал бы.
  const started = useRef(false);

  useEffect(() => {
    if (started.current) {
      return;
    }
    started.current = true;
    session.completeSignIn().then(onDone, () => setFailed(true));
  }, [session, onDone]);

  return <p>{failed ? "Не удалось войти. Попробуйте ещё раз." : "Входим…"}</p>;
}
