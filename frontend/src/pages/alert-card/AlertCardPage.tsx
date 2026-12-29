// Карточка алерта: что сработало, кому ушло и как отреагировали, журнал; оператор может закрыть вручную (ТЗ 7.1, 6.2).
import { ArrowLeftIcon, CircleCheckIcon } from "lucide-react";
import { useCallback, useEffect, useState, type ReactNode } from "react";

import type { AlertDetails, AlertEvidence, AlertsApi, ApiResult } from "../../api/alerts";
import { AlertStatusBadge, SeverityBadge } from "../../components/AlertBadges";
import {
  alertTypeTitle,
  CATEGORY_LABELS,
  defaultCategory,
  formatTime,
  OPEN_ALERT_STATUSES,
} from "../../components/alertLabels";
import { ApiErrorView } from "../../components/ApiErrorView";
import { Loading } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { ReasonDialog } from "../../components/ReasonDialog";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { toast } from "../../components/ui/sonner";
import { CategoryIcon } from "../../components/CategoryIcon";
import { useAutoRefresh } from "../../components/useAutoRefresh";
import { Escalation } from "./Escalation";
import { EvidenceCard } from "./EvidenceCard";
import { Place } from "./Place";
import { Timeline } from "./Timeline";

interface AlertCardPageProps {
  api: AlertsApi;
  alertId: string;
  /** Оператор может закрыть алерт и повторить уведомление. */
  canOperate?: boolean;
  onBack: () => void;
}

export function AlertCardPage({ api, alertId, canOperate = false, onBack }: AlertCardPageProps) {
  const [card, setCard] = useState<ApiResult<AlertDetails> | null>(null);
  const [evidence, setEvidence] = useState<AlertEvidence | null>(null);
  const [version, setVersion] = useState(0);
  const reload = useCallback(() => setVersion((value) => value + 1), []);
  const { startedAt } = useAutoRefresh();
  // Закрытый алерт больше не меняется: по таймеру перечитывается только открытый.
  const isOpen = card?.kind !== "ok" || OPEN_ALERT_STATUSES.includes(card.data.status);
  const refreshKey = isOpen ? startedAt : 0;
  useEffect(() => {
    let cancelled = false;
    api.getAlert(alertId).then(
      (response) => {
        if (!cancelled) {
          // Сбой обновления не стирает карточку, которая уже на экране.
          setCard((previous) => (response.kind === "error" && previous?.kind === "ok" ? previous : response));
        }
      },
      () => undefined,
    );
    api.getEvidence(alertId).then(
      (response) => {
        if (!cancelled && response.kind === "ok") {
          setEvidence(response.data);
        }
      },
      () => undefined,
    );
    return () => {
      cancelled = true;
    };
  }, [api, alertId, version, refreshKey]);

  const timeline = (alert: AlertDetails) => (
    <Timeline key={`${version}:${journalKey(alert)}`} api={api} alertId={alertId} />
  );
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
          <div className="flex flex-col gap-4">
            <Escalation alert={card.data} api={api} canOperate={canOperate} onChanged={reload} />
            {/* Карточки ряда — одной высоты. Без числовой нормы (дверь, документы) вместо графика стоит журнал. */}
            <div className="grid gap-4 lg:grid-cols-3">
              <div className="grid min-w-0 lg:col-span-2">
                {evidence?.norm ? <EvidenceCard evidence={evidence} norm={evidence.norm} /> : timeline(card.data)}
              </div>
              <Facts alert={card.data} evidence={evidence} />
            </div>
            {evidence?.norm && timeline(card.data)}
          </div>
        </>
      )}
    </>
  );
}

/** Меняется, когда в карточке что-то произошло: журнал тогда читается заново, а иначе остаётся как есть. */
function journalKey(alert: AlertDetails): string {
  return [alert.status, ...alert.assignments.map((item) => `${item.id}:${item.status}`)].join(",");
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
  const actions = canOperate && OPEN_ALERT_STATUSES.includes(alert.status) && (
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

function Facts({ alert, evidence }: { alert: AlertDetails; evidence: AlertEvidence | null }) {
  const category = alert.category ?? defaultCategory(alert.type_code);
  const rows: [string, ReactNode][] = [
    [
      "Группа",
      <span key="c" className="inline-flex items-center gap-1.5">
        <CategoryIcon category={category} decorative /> {CATEGORY_LABELS[category]}
      </span>,
    ],
    ["Важность", <SeverityBadge key="s" severity={alert.severity} />],
    ["Сработал", formatTime(alert.triggered_at)],
    ["Закрыт", formatTime(alert.resolved_at)],
    ["Рейс TMS", alert.tms_trip_id ?? "—"],
    ["Заказ TMS", alert.criteria_snapshot.tms_order_id ?? "—"],
    ["Трекер", alert.unit_id ?? "—"],
    ["Камера", alert.compartment ?? "—"],
    ["Датчик", alert.sensor ?? "—"],
    ["Место", evidence?.position ? <Place key="p" position={evidence.position} /> : "—"],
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
