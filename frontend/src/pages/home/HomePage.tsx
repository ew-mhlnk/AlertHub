// Обзор: кто вошёл, состояние сервиса (/health/ready), последние алерты и быстрый переход в разделы.
import { ActivityIcon, ArrowRightIcon } from "lucide-react";
import { useEffect, useState } from "react";

import type { AlertsApi } from "../../api/alerts";
import type { HealthReady } from "../../api/client";
import { ROLE_LABELS } from "../../auth/roles";
import type { ConsoleSession, ConsoleUser } from "../../auth/session";
import { linksFor } from "../../components/adminLinks";
import { Loading } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { StatusBadge } from "../../components/StatusBadge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../../components/ui/card";
import { LoginScreen } from "../login/LoginScreen";
import { RecentAlerts } from "./RecentAlerts";

interface HomePageProps {
  session: ConsoleSession;
  loadHealth: () => Promise<HealthReady>;
  /** Переход к списку алертов; без него блок последних алертов не показывается. */
  onOpenAlerts?: () => void;
  /** Переход в раздел консоли; без него быстрые ссылки не показываются. */
  onNavigate?: (path: string) => void;
  alertsApi?: AlertsApi;
}

export function HomePage({ session, loadHealth, onOpenAlerts, onNavigate, alertsApi }: HomePageProps) {
  const [user, setUser] = useState<ConsoleUser | null | undefined>(undefined);

  useEffect(() => {
    void session.currentUser().then(setUser);
  }, [session]);

  if (user === undefined) {
    return <Loading />;
  }
  if (user === null) {
    return <LoginScreen session={session} />;
  }
  return (
    <>
      <PageHeader
        title={
          <>
            Здравствуйте, <span data-testid="user-name">{user.name}</span>
          </>
        }
        description={
          <>
            Ваши роли:{" "}
            <span data-testid="user-roles">
              {user.roles.length > 0 ? user.roles.map((role) => ROLE_LABELS[role]).join(", ") : "нет"}
            </span>
          </>
        }
      />
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2">
          {alertsApi && onOpenAlerts && onNavigate && (
            <RecentAlerts api={alertsApi} onOpenAll={onOpenAlerts} onOpen={(id) => onNavigate(`/alerts/${id}`)} />
          )}
        </div>
        <HealthCard loadHealth={loadHealth} />
      </div>
      {onNavigate && <Sections user={user} onNavigate={onNavigate} />}
    </>
  );
}

const DEPENDENCY_LABELS: Record<string, string> = {
  database: "База данных",
  broker: "Брокер сообщений",
  cache: "Кэш",
  pft_heartbeat: "Связь с PFT",
};

function HealthCard({ loadHealth }: { loadHealth: () => Promise<HealthReady> }) {
  const [health, setHealth] = useState<HealthReady | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    loadHealth().then(setHealth, () => setFailed(true));
  }, [loadHealth]);
  return (
    <Card className="self-start">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <ActivityIcon className="size-4 text-muted-foreground" /> Состояние сервиса
        </CardTitle>
      </CardHeader>
      <CardContent className="py-1">
        {failed && <p className="py-3 text-sm text-destructive">Не удалось получить состояние сервиса</p>}
        {!failed && health === null && <Loading />}
        {health && (
          <ul className="divide-y">
            {Object.entries(health.checks)
              .filter(([, status]) => status != null)
              .map(([name, status]) => (
                <StatusBadge key={name} label={DEPENDENCY_LABELS[name] ?? name} healthy={status === "ok"} />
              ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

function Sections({ user, onNavigate }: { user: ConsoleUser; onNavigate: (path: string) => void }) {
  const links = linksFor(user.roles).filter((link) => link.path !== "/");
  return (
    <section aria-label="Разделы" className="mt-8">
      <h2 className="mb-3 text-sm font-semibold">Разделы</h2>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {links.map((link) => {
          const Icon = link.icon;
          return (
            <button key={link.path} onClick={() => onNavigate(link.path)} className="text-left">
              <Card className="group flex items-center gap-3 px-4 py-3 transition-colors hover:border-primary/50 hover:bg-muted/40">
                <Icon className="size-5 text-muted-foreground" />
                <CardDescription className="flex-1 text-sm font-medium text-foreground">{link.label}</CardDescription>
                <ArrowRightIcon className="size-4 text-muted-foreground opacity-0 transition-opacity group-hover:opacity-100" />
              </Card>
            </button>
          );
        })}
      </div>
    </section>
  );
}
