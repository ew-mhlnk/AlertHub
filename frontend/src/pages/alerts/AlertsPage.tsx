// Страница «Алерты»: список от новых к старым с фильтрами по статусу, типу, рейсу и трекеру (ТЗ 7.1).
// Фильтры применяются кнопкой «Найти», следующая страница — кнопкой «Показать ещё» (курсор API).
import { useCallback, useState, type FormEvent } from "react";

import {
  EMPTY_FILTER,
  type AlertFilter,
  type AlertsApi,
  type AlertStatus,
  type AlertSummary,
} from "../../api/alerts";
import { ALERT_STATUS_LABELS, SEVERITY_LABELS, formatTime } from "../../components/alertLabels";
import { usePagedList } from "../../components/usePagedList";

interface AlertsPageProps {
  api: AlertsApi;
  onOpen: (alertId: string) => void;
}

const TEXT_FILTERS: { name: "type_code" | "tms_trip_id" | "unit_id"; label: string }[] = [
  { name: "type_code", label: "Тип" },
  { name: "tms_trip_id", label: "Рейс TMS" },
  { name: "unit_id", label: "Трекер" },
];

export function AlertsPage({ api, onOpen }: AlertsPageProps) {
  const [draft, setDraft] = useState<AlertFilter>(EMPTY_FILTER);
  const [filter, setFilter] = useState<AlertFilter>(EMPTY_FILTER);
  const load = useCallback((cursor: string | null) => api.listAlerts(filter, cursor), [api, filter]);
  const list = usePagedList(load);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    setFilter(draft);
  };

  return (
    <main>
      <h1>Алерты</h1>
      <form onSubmit={submit} aria-label="Фильтры">
        <label>
          Статус{" "}
          <select
            value={draft.status}
            onChange={(event) => setDraft({ ...draft, status: event.target.value as AlertStatus | "" })}
          >
            <option value="">все</option>
            {Object.entries(ALERT_STATUS_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        {TEXT_FILTERS.map(({ name, label }) => (
          <label key={name}>
            {" "}
            {label} <input value={draft[name]} onChange={(event) => setDraft({ ...draft, [name]: event.target.value })} />
          </label>
        ))}{" "}
        <button type="submit">Найти</button>
      </form>
      {list.error !== null && <p role="alert">{list.error}</p>}
      <AlertsTable items={list.items} onOpen={onOpen} />
      {!list.loading && list.error === null && list.items.length === 0 && <p>Алертов не найдено</p>}
      {list.loading && <p>Загрузка…</p>}
      {list.hasMore && !list.loading && <button onClick={list.loadMore}>Показать ещё</button>}
    </main>
  );
}

function AlertsTable({ items, onOpen }: { items: AlertSummary[]; onOpen: AlertsPageProps["onOpen"] }) {
  if (items.length === 0) {
    return null;
  }
  return (
    <table>
      <thead>
        <tr>
          <th>Сработал</th>
          <th>Тип</th>
          <th>Важность</th>
          <th>Статус</th>
          <th>Рейс</th>
          <th>Трекер</th>
        </tr>
      </thead>
      <tbody>
        {items.map((alert) => (
          <tr key={alert.id} data-testid="alert-row">
            <td>
              <a
                href={`/alerts/${alert.id}`}
                onClick={(event) => {
                  event.preventDefault();
                  onOpen(alert.id);
                }}
              >
                {formatTime(alert.triggered_at)}
              </a>
            </td>
            <td>{alert.type_code}</td>
            <td>{SEVERITY_LABELS[alert.severity] ?? alert.severity}</td>
            <td>
              {ALERT_STATUS_LABELS[alert.status]}
              {alert.late && " (данные опоздали)"}
            </td>
            <td>{alert.tms_trip_id ?? "—"}</td>
            <td>{alert.unit_id ?? "—"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
