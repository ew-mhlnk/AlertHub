// Карточка алерта: что сработало, кому ушло и как отреагировали, журнал; оператор может закрыть вручную (ТЗ 7.1, 6.2).
import { ArrowLeftIcon, CircleCheckIcon } from "lucide-react";
import { useCallback, useEffect, useState, type ReactNode } from "react";

import type { AlertDetails, AlertsApi, ApiResult } from "../../api/alerts";
import { AlertStatusBadge, SeverityBadge } from "../../components/AlertBadges";
import { alertTypeTitle, formatTime } from "../../components/alertLabels";
import { ApiErrorView } from "../../components/ApiErrorView";
import { Loading } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { ReasonDialog } from "../../components/ReasonDialog";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { toast } from "../../components/ui/sonner";
import { Recipients } from "./Recipients";
import { Timeline } from "./Timeline";

interface AlertCardPageProps {
  api: AlertsApi;
  alertId: string;
  /** Оператор может закрыть алерт и повторить уведомление. */
  canOperate?: boolean;
  onBack: () => void;
}

const OPEN_STATUSES = ["created", "notified", "acknowledged", "escalated"];

export function AlertCardPage({ api, alertId, canOperate = false, onBack }: AlertCardPageProps) {
  const [card, setCard] = useState<ApiResult<AlertDetails> | null>(null);
  const [version, setVersion] = useState(0);
  const reload = useCallback(() => setVersion((value) => value + 1), []);
  useEffect(() => {
    let cancelled = false;
    void api.getAlert(alertId).then((response) => {
      if (!cancelled) {
        setCard(response);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [api, alertId, version]);

  return (
    <>
      <Button variant="ghost" size="sm" className="-ml-2 mb-3" onClick={onBack}>
        <ArrowLeftIcon /> Все алерты
      </Button>
      {card === null && <Loading />}
      {card?.kind === "error" && <ApiErrorView error={card} />}
      {card?.kind === "ok" && (
        <>
          <Header alert={card.data} api={api} canOperate={canOperate} onChanged={reload} />
          {/* Верхний ряд — карточки одной высоты, журнал ниже на всю ширину. */}
          <div className="grid gap-4 lg:grid-cols-3">
            <div className="grid min-w-0 lg:col-span-2">
              <Recipients alert={card.data} api={api} canOperate={canOperate} onChanged={reload} />
            </div>
            <Facts alert={card.data} />
            <div className="min-w-0 lg:col-span-3">
              <Timeline key={version} api={api} alertId={alertId} />
            </div>
          </div>
        </>
      )}
    </>
  );
}

interface HeaderProps {
  alert: AlertDetails;
  api: AlertsApi;
  canOperate: boolean;
  onChanged: () => void;
}

function Header({ alert, api, canOperate, onChanged }: HeaderProps) {
  const close = async (reason: string) => {
    const response = await api.closeAlert(alert.id, reason);
    if (response.kind === "error") {
      return response;
    }
    toast.success("Алерт закрыт");
    onChanged();
    return null;
  };
  const actions = canOperate && OPEN_STATUSES.includes(alert.status) && (
    <ReasonDialog
      trigger={
        <Button variant="outline">
          <CircleCheckIcon /> Закрыть вручную
        </Button>
      }
      title="Закрыть алерт вручную"
      description="Эскалации отменятся, в журнале появится запись с вашей причиной."
      confirmLabel="Закрыть алерт"
      onConfirm={close}
    />
  );
  return (
    <PageHeader
      title={
        <span className="flex flex-wrap items-center gap-2">
          {alertTypeTitle(alert.type_code)} <AlertStatusBadge status={alert.status} />
        </span>
      }
      description={`${alert.type_code} · сработал ${formatTime(alert.triggered_at)}`}
      actions={actions}
    />
  );
}

function Facts({ alert }: { alert: AlertDetails }) {
  const rows: [string, ReactNode][] = [
    ["Важность", <SeverityBadge key="s" severity={alert.severity} />],
    ["Сработал", formatTime(alert.triggered_at)],
    ["Закрыт", formatTime(alert.resolved_at)],
    ["Рейс TMS", alert.tms_trip_id ?? "—"],
    ["Трекер", alert.unit_id ?? "—"],
    ["Камера", alert.compartment ?? "—"],
    ["Датчик", alert.sensor ?? "—"],
  ];
  return (
    <Card>
      <CardHeader>
        <CardTitle>Подробности</CardTitle>
      </CardHeader>
      <CardContent>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2.5 text-sm">
          {rows.map(([label, value]) => (
            <div key={label} className="contents">
              <dt className="text-muted-foreground">{label}</dt>
              <dd className="text-right">{value}</dd>
            </div>
          ))}
        </dl>
        {alert.late && (
          <Badge variant="outline" className="mt-4">
            Данные пришли с опозданием: нарушение уже в прошлом
          </Badge>
        )}
      </CardContent>
    </Card>
  );
}
