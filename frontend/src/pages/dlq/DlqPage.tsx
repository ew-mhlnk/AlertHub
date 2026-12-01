// Разбор DLQ: сообщения, которые Alert Hub не смог обработать, повтор или выброс с причиной (AGENTS 4, п. 29).
// Что делать с каждым видом ошибки — docs/runbooks/dlq-growing.md. Каждое решение пишется в AuditLog.
import { useCallback, useState } from "react";

import type { AdminApi, DlqMessage, DlqStatus } from "../../api/admin";
import type { ApiFailure } from "../../api/http";
import { formatTime } from "../../components/alertLabels";
import { ApiErrorView } from "../../components/ApiErrorView";
import { usePagedList } from "../../components/usePagedList";

const STATUS_LABELS: Record<DlqStatus, string> = {
  new: "ждёт разбора",
  replayed: "повторено",
  discarded: "выброшено",
};

interface DlqPageProps {
  api: AdminApi;
  /** Повторять и выбрасывать может оператор; аудитор только смотрит. */
  canResolve: boolean;
}

export function DlqPage({ api, canResolve }: DlqPageProps) {
  const [status, setStatus] = useState<DlqStatus | "">("new");
  const [version, setVersion] = useState(0);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<ApiFailure | null>(null);
  // version в зависимостях: после решения список перечитывается с первой страницы.
  const load = useCallback((cursor: string | null) => api.listDlq(status, cursor), [api, status, version]); // eslint-disable-line react-hooks/exhaustive-deps
  const list = usePagedList<DlqMessage>(load);

  const resolve = async (message: DlqMessage, action: "replay" | "discard") => {
    const response = await api.resolveDlq(message.id, action, reason);
    if (response.kind === "ok") {
      setError(null);
      setVersion((value) => value + 1);
    } else {
      setError(response);
    }
  };

  return (
    <main>
      <h1>Очередь ошибок (DLQ)</h1>
      <p>
        <label>
          Показать{" "}
          <select value={status} onChange={(event) => setStatus(event.target.value as DlqStatus | "")}>
            <option value="">все</option>
            {Object.entries(STATUS_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        {canResolve && (
          <label>
            {" "}
            Причина решения <input value={reason} onChange={(event) => setReason(event.target.value)} size={50} />
          </label>
        )}
      </p>
      <ApiErrorView error={error} />
      {list.error !== null && <p role="alert">{list.error}</p>}
      <DlqTable
        items={list.items}
        canResolve={canResolve}
        reasonReady={reason.trim().length >= 3}
        onResolve={(message, action) => void resolve(message, action)}
      />
      {!list.loading && list.error === null && list.items.length === 0 && <p>Сообщений нет</p>}
      {list.loading && <p>Загрузка…</p>}
      {list.hasMore && !list.loading && <button onClick={list.loadMore}>Показать ещё</button>}
      {canResolve && <p>Кнопки становятся доступны, когда заполнена причина (не короче 3 символов).</p>}
    </main>
  );
}

interface TableProps {
  items: DlqMessage[];
  canResolve: boolean;
  reasonReady: boolean;
  onResolve: (message: DlqMessage, action: "replay" | "discard") => void;
}

function DlqTable({ items, canResolve, reasonReady, onResolve }: TableProps) {
  return (
    <table>
      <thead>
        <tr>
          <th>Получено</th>
          <th>Источник</th>
          <th>Ошибка</th>
          <th>Начало сообщения</th>
          <th>Статус</th>
          {canResolve && <th>Решение</th>}
        </tr>
      </thead>
      <tbody>
        {items.map((message) => (
          <tr key={message.id} data-testid="dlq-row">
            <td>{formatTime(message.received_at)}</td>
            <td>
              {message.source} / {message.routing_key}
            </td>
            <td>{message.error}</td>
            <td>
              <code>{message.payload_preview ?? "скрыто"}</code>
            </td>
            <td>{STATUS_LABELS[message.status]}</td>
            {canResolve && (
              <td>
                {message.status === "new" && (
                  <>
                    <button disabled={!reasonReady} onClick={() => onResolve(message, "replay")}>
                      Повторить
                    </button>{" "}
                    <button disabled={!reasonReady} onClick={() => onResolve(message, "discard")}>
                      Выбросить
                    </button>
                  </>
                )}
              </td>
            )}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
