// Сюда SSO возвращает браузер после входа: обмениваем код на токены (PKCE) и уходим на главную.
import { useEffect, useRef, useState } from "react";

import type { ConsoleSession } from "../../auth/session";
import { Loading } from "../../components/ListState";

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

  return failed ? (
    <p className="py-10 text-center text-destructive">Не удалось войти. Попробуйте ещё раз.</p>
  ) : (
    <Loading text="Входим…" />
  );
}
