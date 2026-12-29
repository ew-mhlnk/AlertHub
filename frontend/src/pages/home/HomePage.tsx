// Обзор: сколько алертов открыто, график за сутки, состояние сервиса (/health/ready) и список «Ждут реакции».
import { useEffect, useMemo, useState, type ReactNode } from "react";

import type { AlertsApi } from "../../api/alerts";
import type { HealthReady } from "../../api/client";
import { ROLE_LABELS } from "../../auth/roles";
import type { ConsoleSession, ConsoleUser } from "../../auth/session";
import { OPEN_ALERT_STATUSES } from "../../components/alertLabels";
import { Loading } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { StatusBadge } from "../../components/StatusBadge";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { LoginScreen } from "../login/LoginScreen";
import { DayChart, OpenTiles } from "./AlertStrip";
import { OpenAlerts } from "./OpenAlerts";
import { useAlertScan } from "./useAlertScan";

interface HomePageProps {
  session: ConsoleSession;
  loadHealth: () => Promise<HealthReady>;
  /** Переход к списку алертов; без него блок последних алертов не показывается. */
  onOpenAlerts?: () => void;
  /** Переход в раздел консоли; без него сводка алертов не показывается. */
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
        title="Обзор"
        description={
          <>
            <span data-testid="user-name">{user.name}</span>, доступ:{" "}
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
    <div className="flex flex-col gap-4">
      <OpenTiles open={open} />
      {/* Карточки ряда тянутся до одной высоты (stretch у grid по умолчанию). */}
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <DayChart day={day} now={now} />
        {children}
      </div>
      <OpenAlerts open={open} now={now} onOpenAll={onOpenAll} onOpen={(id) => onNavigate(`/alerts/${id}`)} />
    </div>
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
    <Card className="flex flex-col">
      <CardHeader>
        <CardTitle>Состояние сервиса</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col py-1">
        {failed && <p className="py-3 text-sm text-destructive">Не удалось получить состояние сервиса</p>}
        {!failed && health === null && <Loading />}
        {health && (
          <ul className="flex flex-1 flex-col divide-y">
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
