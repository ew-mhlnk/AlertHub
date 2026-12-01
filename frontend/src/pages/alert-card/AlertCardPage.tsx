// Карточка алерта: что сработало, кому ушло и как отреагировали, и журнал событий по времени (ТЗ 7.1, 6.2).
import { useCallback, useEffect, useState } from "react";

import type { AlertDetails, AlertsApi, ApiResult, Assignment, TimelineEntry } from "../../api/alerts";
import {
  ALERT_STATUS_LABELS,
  ASSIGNMENT_STATUS_LABELS,
  SEVERITY_LABELS,
  TIMELINE_EVENT_LABELS,
  formatTime,
} from "../../components/alertLabels";
import { usePagedList } from "../../components/usePagedList";

interface AlertCardPageProps {
  api: AlertsApi;
  alertId: string;
  onBack: () => void;
}

export function AlertCardPage({ api, alertId, onBack }: AlertCardPageProps) {
  const [card, setCard] = useState<ApiResult<AlertDetails> | null>(null);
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
  }, [api, alertId]);

  return (
    <main>
      <p>
        <button onClick={onBack}>← Все алерты</button>
      </p>
      {card === null && <p>Загрузка…</p>}
      {card?.kind === "error" && <p role="alert">{card.message}</p>}
      {card?.kind === "ok" && <AlertSummaryBlock alert={card.data} />}
      {card?.kind === "ok" && <Recipients assignments={card.data.assignments} />}
      {card?.kind === "ok" && <Timeline api={api} alertId={alertId} />}
    </main>
  );
}

function AlertSummaryBlock({ alert }: { alert: AlertDetails }) {
  return (
    <>
      <h1>
        Алерт {alert.type_code}: {ALERT_STATUS_LABELS[alert.status]}
      </h1>
      <dl>
        <dt>Важность</dt>
        <dd>{SEVERITY_LABELS[alert.severity] ?? alert.severity}</dd>
        <dt>Сработал</dt>
        <dd>{formatTime(alert.triggered_at)}</dd>
        <dt>Закрыт</dt>
        <dd>{formatTime(alert.resolved_at)}</dd>
        <dt>Рейс TMS</dt>
        <dd>{alert.tms_trip_id ?? "—"}</dd>
        <dt>Трекер, отсек, датчик</dt>
        <dd>{[alert.unit_id, alert.compartment, alert.sensor].filter((part) => part != null).join(", ") || "—"}</dd>
      </dl>
      {alert.late && <p>Данные пришли с опозданием: нарушение уже в прошлом.</p>}
    </>
  );
}

function Recipients({ assignments }: { assignments: Assignment[] }) {
  return (
    <>
      <h2>Получатели</h2>
      {assignments.length === 0 && <p>Получателей нет</p>}
      <ul>
        {assignments.map((assignment) => (
          <li key={assignment.id} data-testid="recipient">
            Уровень {assignment.level}: {assignment.employee_name ?? "сотрудник"} —{" "}
            {ASSIGNMENT_STATUS_LABELS[assignment.status] ?? assignment.status}
            {assignment.reacted_at ? `, ${formatTime(assignment.reacted_at)}` : `, срок до ${formatTime(assignment.sla_deadline)}`}
            {assignment.comment ? ` («${assignment.comment}»)` : ""}
          </li>
        ))}
      </ul>
    </>
  );
}

function Timeline({ api, alertId }: { api: AlertsApi; alertId: string }) {
  const load = useCallback((cursor: string | null) => api.getTimeline(alertId, cursor), [api, alertId]);
  const timeline = usePagedList<TimelineEntry>(load);
  return (
    <>
      <h2>Журнал</h2>
      {timeline.error !== null && <p role="alert">{timeline.error}</p>}
      <ol>
        {timeline.items.map((entry) => (
          <li key={entry.id} data-testid="timeline-entry">
            {formatTime(entry.recorded_at)} — {TIMELINE_EVENT_LABELS[entry.event] ?? entry.event}
            {entry.actor_type && entry.actor_type !== "system" ? ` (${entry.actor_id ?? entry.actor_type})` : ""}
          </li>
        ))}
      </ol>
      {timeline.loading && <p>Загрузка…</p>}
      {timeline.hasMore && !timeline.loading && <button onClick={timeline.loadMore}>Показать ещё</button>}
    </>
  );
}
