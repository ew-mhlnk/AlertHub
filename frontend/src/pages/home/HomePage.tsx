// Обзор: «самописец» алертов за сутки, открытые алерты, состояние сервиса (/health/ready) и разделы.
import { useEffect, useMemo, useState, type ReactNode } from "react";

import type { AlertsApi } from "../../api/alerts";
import type { HealthReady } from "../../api/client";
import { ROLE_LABELS } from "../../auth/roles";
import type { ConsoleSession, ConsoleUser } from "../../auth/session";
import { linksFor, NAV_GROUPS } from "../../components/adminLinks";
import { OPEN_ALERT_STATUSES } from "../../components/alertLabels";
import { Loading } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { StatusBadge } from "../../components/StatusBadge";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { LoginScreen } from "../login/LoginScreen";
import { AlertStrip } from "./AlertStrip";
import { OpenAlerts } from "./OpenAlerts";
import { useAlertScan } from "./useAlertScan";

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
      {alertsApi && onOpenAlerts && onNavigate ? (
        <AlertsOverview api={alertsApi} onOpenAll={onOpenAlerts} onNavigate={onNavigate}>
          <HealthCard loadHealth={loadHealth} />
        </AlertsOverview>
      ) : (
        <div className="max-w-md">
          <HealthCard loadHealth={loadHealth} />
        </div>
      )}
      {onNavigate && <Sections user={user} onNavigate={onNavigate} />}
    </>
  );
}

interface AlertsOverviewProps {
  api: AlertsApi;
  onOpenAll: () => void;
  onNavigate: (path: string) => void;
  children: ReactNode;
}

/** Две выборки на весь обзор: открытые сейчас и сработавшие за сутки. Время «сейчас» фиксируется при открытии. */
function AlertsOverview({ api, onOpenAll, onNavigate, children }: AlertsOverviewProps) {
  const [now] = useState(() => Date.now());
  const openScan = useMemo(() => ({ statuses: OPEN_ALERT_STATUSES }), []);
  const dayScan = useMemo(() => ({ triggeredFrom: new Date(now - 24 * 3_600_000).toISOString() }), [now]);
  const open = useAlertScan(api, openScan);
  const day = useAlertScan(api, dayScan);
  return (
    <>
      <AlertStrip open={open} day={day} now={now} />
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <OpenAlerts open={open} now={now} onOpenAll={onOpenAll} onOpen={(id) => onNavigate(`/alerts/${id}`)} />
        </div>
        <div className="flex flex-col gap-6">{children}</div>
      </div>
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
    <Card>
      <CardHeader className="py-4">
        <CardTitle>Состояние сервиса</CardTitle>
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
  const links = linksFor(user.roles).filter((link) => link.group !== undefined);
  const groups = NAV_GROUPS.map((group) => ({
    group,
    links: links.filter((link) => link.group === group),
  })).filter((entry) => entry.links.length > 0);
  return (
    <section aria-label="Разделы" className="mt-10 grid gap-x-8 gap-y-6 border-t pt-6 sm:grid-cols-2 lg:grid-cols-4">
      {groups.map(({ group, links: groupLinks }) => (
        <div key={group}>
          <h2 className="mb-2 text-xs text-muted-foreground">{group}</h2>
          <ul className="flex flex-col">
            {groupLinks.map((link) => {
              const Icon = link.icon;
              return (
                <li key={link.path}>
                  <a
                    href={link.path}
                    onClick={(event) => {
                      event.preventDefault();
                      onNavigate(link.path);
                    }}
                    className="-mx-2 flex items-center gap-2.5 rounded-md px-2 py-1.5 text-sm outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring/50"
                  >
                    <Icon className="size-4 text-muted-foreground" />
                    {link.label}
                  </a>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </section>
  );
}
