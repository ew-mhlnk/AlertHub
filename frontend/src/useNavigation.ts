// Переходы по консоли через history API, без библиотеки роутера. Несохранённые правки сначала спрашивают.
import { useCallback, useEffect, useState } from "react";

import { useLeave } from "./components/LeaveGuard";

export interface Navigation {
  path: string;
  navigate: (target: string) => void;
  goHome: () => void;
}

export function useNavigation(): Navigation {
  const [path, setPath] = useState(window.location.pathname);
  const leave = useLeave();
  const open = useCallback((target: string) => {
    window.history.pushState(null, "", target);
    // Параметры (?tab=…) читает сама страница, для выбора страницы нужен только путь.
    setPath(window.location.pathname);
  }, []);
  const navigate = useCallback((target: string) => void leave(() => open(target)), [leave, open]);
  const goHome = useCallback(() => {
    window.history.replaceState(null, "", "/");
    setPath("/");
  }, []);
  useEffect(() => {
    // «Назад» в браузере меняет адрес до вопроса, поэтому, если правки не сохранены, возвращаем адрес страницы.
    const onPopState = () => {
      const target = `${window.location.pathname}${window.location.search}`;
      let asked = false;
      const left = leave(() => (asked ? open(target) : setPath(window.location.pathname)));
      if (!left) {
        asked = true;
        window.history.pushState(null, "", path);
      }
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, [leave, open, path]);
  return { path, navigate, goHome };
}
