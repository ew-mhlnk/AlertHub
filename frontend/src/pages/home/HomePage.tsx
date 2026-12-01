// Главная страница каркаса: кто вошёл, с какими ролями, и состояние сервиса по /health/ready.
// Отсюда — переход к списку алертов и к разделам администрирования, открытым ролям пользователя.
import { useEffect, useState } from "react";

import type { HealthReady } from "../../api/client";
import type { ConsoleSession, ConsoleUser } from "../../auth/session";
import { StatusBadge } from "../../components/StatusBadge";
import { linksFor } from "../../components/adminLinks";

interface HomePageProps {
  session: ConsoleSession;
  loadHealth: () => Promise<HealthReady>;
  /** Переход к списку алертов; без него ссылка не показывается. */
  onOpenAlerts?: () => void;
  /** Переход в раздел администрирования; без него разделы не показываются. */
  onNavigate?: (path: string) => void;
}

const DEPENDENCY_LABELS: Record<string, string> = {
  database: "База данных",
  broker: "Брокер сообщений",
  cache: "Кэш",
  pft_heartbeat: "Связь с PFT",
};

export function HomePage({ session, loadHealth, onOpenAlerts, onNavigate }: HomePageProps) {
  const [user, setUser] = useState<ConsoleUser | null | undefined>(undefined);
  const [health, setHealth] = useState<HealthReady | null>(null);
  const [healthError, setHealthError] = useState(false);

  useEffect(() => {
    void session.currentUser().then(setUser);
    loadHealth().then(setHealth, () => setHealthError(true));
  }, [session, loadHealth]);

  if (user === undefined) {
    return <p>Загрузка…</p>;
  }
  if (user === null) {
    return (
      <main>
        <h1>Alert Hub</h1>
        <button onClick={() => void session.signIn()}>Войти</button>
      </main>
    );
  }
  return (
    <main>
      <h1>Alert Hub</h1>
      <p>
        Вы вошли как <strong data-testid="user-name">{user.name}</strong>, роли:{" "}
        <span data-testid="user-roles">{user.roles.length > 0 ? user.roles.join(", ") : "нет"}</span>
      </p>
      <button onClick={() => void session.signOut()}>Выйти</button>
      {onOpenAlerts && (
        <p>
          <button onClick={onOpenAlerts}>Алерты</button>
        </p>
      )}
      {onNavigate && linksFor(user.roles).length > 0 && (
        <nav aria-label="Администрирование">
          {linksFor(user.roles).map((link) => (
            <button key={link.path} onClick={() => onNavigate(link.path)}>
              {link.label}
            </button>
          ))}
        </nav>
      )}
      <h2>Состояние сервиса</h2>
      {healthError && <p>Не удалось получить состояние сервиса</p>}
      {health && (
        <ul>
          {Object.entries(health.checks).map(([name, status]) => (
            <StatusBadge key={name} label={DEPENDENCY_LABELS[name] ?? name} healthy={status === "ok"} />
          ))}
        </ul>
      )}
    </main>
  );
}
