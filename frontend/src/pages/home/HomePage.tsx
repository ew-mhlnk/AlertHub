// Обзор: сколько алертов открыто, график за сутки, состояние сервиса (/health/ready),
// «Горят сейчас» и просьбы заполнить заказы по менеджерам.
import { useEffect, useMemo, useState, type ReactNode } from "react";

import type { AlertsApi } from "../../api/alerts";
import type { HealthReady } from "../../api/client";
import { ROLE_LABELS } from "../../auth/roles";
import type { ConsoleSession, ConsoleUser } from "../../auth/session";
import { HOT_CATEGORIES, OPEN_ALERT_STATUSES } from "../../components/alertLabels";
import { Loading } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { RefreshStatus } from "../../components/RefreshStatus";
import { useAutoRefresh } from "../../components/useAutoRefresh";
import { StatusBadge } from "../../components/StatusBadge";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { LoginScreen } from "../login/LoginScreen";
import { DayChart, OpenTiles } from "./AlertStrip";
import { OpenAlerts } from "./OpenAlerts";
import { OrderRequests } from "./OrderRequests";
import { OtherGroups } from "./OtherGroups";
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
  if (alertsApi && onOpenAlerts && onNavigate) {
    return (
      <AlertsOverview
        user={user}
        api={alertsApi}
        loadHealth={loadHealth}
        onOpenAll={onOpenAlerts}
        onNavigate={onNavigate}
      />
    );
  }
  return (
    <>
      <HomeHeader user={user} />
      <div className="max-w-md">
        <HealthCard loadHealth={loadHealth} />
      </div>
    </>
  );
}

function HomeHeader({ user, actions }: { user: ConsoleUser; actions?: ReactNode }) {
  return (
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
      actions={actions}
    />
  );
}

interface AlertsOverviewProps {
  user: ConsoleUser;
  api: AlertsApi;
  loadHealth: () => Promise<HealthReady>;
  onOpenAll: () => void;
  onNavigate: (path: string) => void;
}

/** Три выборки: все открытые, горящие отдельно (поток просьб по заказам их не вытеснит) и сработавшие за сутки. Раз в 30 с всё читается заново. */
function AlertsOverview({ user, api, loadHealth, onOpenAll, onNavigate }: AlertsOverviewProps) {
  const { startedAt: now, refresh } = useAutoRefresh();
  // now в зависимостях: каждый запуск обновления — новая выборка.
  const openScan = useMemo(() => ({ statuses: OPEN_ALERT_STATUSES }), [now]); // eslint-disable-line react-hooks/exhaustive-deps
  const hotScan = useMemo(() => ({ ...openScan, categories: HOT_CATEGORIES }), [openScan]);
  const dayScan = useMemo(() => ({ triggeredFrom: new Date(now - 24 * 3_600_000).toISOString() }), [now]);
  const open = useAlertScan(api, openScan);
  const hot = useAlertScan(api, hotScan);
  const day = useAlertScan(api, dayScan);
  const scans = [open, hot, day];
  const times = scans.map((scan) => scan.loadedAt).filter((time) => time !== null);
  const loadedAt = times.length === scans.length ? Math.min(...times) : null;
  const openAlert = (id: string) => onNavigate(`/alerts/${id}`);
  const openTab = (tab: string) => onNavigate(`/alerts?tab=${tab}`);
  return (
    <>
      <HomeHeader
        user={user}
        actions={<RefreshStatus loadedAt={loadedAt} stale={scans.some((scan) => scan.stale)} onRefresh={refresh} />}
      />
      <div className="flex flex-col gap-4">
        <OpenTiles open={open} />
        {/* Карточки ряда тянутся до одной высоты (stretch у grid по умолчанию). */}
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_20rem]">
          <DayChart day={day} now={now} />
          <HealthCard loadHealth={loadHealth} refreshKey={now} />
        </div>
        <OpenAlerts
          open={hot}
          onOpenAll={onOpenAll}
          onOpen={openAlert}
          footer={<OtherGroups alerts={open.items} onOpenTab={openTab} />}
        />
        <OrderRequests
          alerts={open.items.filter((alert) => alert.category === "order")}
          now={now}
          onOpen={openAlert}
          onOpenAll={() => openTab("documents")}
        />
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

interface HealthCardProps {
  loadHealth: () => Promise<HealthReady>;
  /** Новое значение — прочитать состояние заново. */
  refreshKey?: number;
}

function HealthCard({ loadHealth, refreshKey }: HealthCardProps) {
  const [health, setHealth] = useState<HealthReady | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let cancelled = false;
    const apply = (next: HealthReady | null) => {
      if (!cancelled) {
        setHealth(next);
        setFailed(next === null);
      }
    };
    loadHealth().then(apply, () => apply(null));
    return () => {
      cancelled = true;
    };
  }, [loadHealth, refreshKey]);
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
