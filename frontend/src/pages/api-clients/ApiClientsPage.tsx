// Клиенты API: кто и с какими правами ходит в /api/v1, выдача и отключение ключей (ТЗ 7.2; AGENTS 4, п. 21).
// Ключ показывается один раз — сразу после выдачи; в БД хранится только его хэш.
import { useCallback, useState, type FormEvent } from "react";

import type { AdminApi, ApiClient, ApiClientCreated, ApiClientScope } from "../../api/admin";
import type { ApiFailure } from "../../api/http";
import { formatTime } from "../../components/alertLabels";
import { ApiErrorView } from "../../components/ApiErrorView";
import { usePagedList } from "../../components/usePagedList";

const SCOPES: ApiClientScope[] = [
  "events:write",
  "checks:write",
  "alerts:read",
  "alerts:read:all",
  "alerts:close",
  "reactions:write",
  "webhooks:manage",
  "directories:manage",
  "units:manage",
  "ops:manage",
  "api_clients:manage",
];
const IDENTITY_SYSTEMS = ["tms", "truckoffice", "telegram", "viber", "email"] as const;

interface ApiClientsPageProps {
  api: AdminApi;
  /** Выдавать и отключать ключи может только администратор. */
  canManage: boolean;
}

export function ApiClientsPage({ api, canManage }: ApiClientsPageProps) {
  const [version, setVersion] = useState(0);
  const [issued, setIssued] = useState<ApiClientCreated | null>(null);
  const [error, setError] = useState<ApiFailure | null>(null);
  const load = useCallback((cursor: string | null) => api.listApiClients(cursor), [api, version]); // eslint-disable-line react-hooks/exhaustive-deps
  const list = usePagedList<ApiClient>(load);

  const deactivate = async (client: ApiClient) => {
    const response = await api.deactivateApiClient(client.id);
    setError(response.kind === "ok" ? null : response);
    setVersion((value) => value + 1);
  };

  return (
    <main>
      <h1>Клиенты API</h1>
      {issued !== null && (
        <section role="status">
          <h2>Ключ для «{issued.name}»</h2>
          <p>Скопируйте его сейчас: больше он показан не будет.</p>
          <code data-testid="issued-key">{issued.api_key}</code>
        </section>
      )}
      <ApiErrorView error={error} />
      {canManage && (
        <NewClientForm
          api={api}
          onIssued={(client) => {
            setIssued(client);
            setVersion((value) => value + 1);
          }}
        />
      )}
      {list.error !== null && <p role="alert">{list.error}</p>}
      <ApiClientsTable items={list.items} canManage={canManage} onDeactivate={(client) => void deactivate(client)} />
      {list.loading && <p>Загрузка…</p>}
      {list.hasMore && !list.loading && <button onClick={list.loadMore}>Показать ещё</button>}
    </main>
  );
}

interface TableProps {
  items: ApiClient[];
  canManage: boolean;
  onDeactivate: (client: ApiClient) => void;
}

function ApiClientsTable({ items, canManage, onDeactivate }: TableProps) {
  return (
    <table>
      <thead>
        <tr>
          <th>Название</th>
          <th>Права</th>
          <th>От имени системы</th>
          <th>Создан</th>
          <th>Состояние</th>
        </tr>
      </thead>
      <tbody>
        {items.map((client) => (
          <tr key={client.id} data-testid="api-client-row">
            <td>{client.name}</td>
            <td>{client.scopes.join(", ")}</td>
            <td>{client.identity_system ?? "—"}</td>
            <td>{formatTime(client.created_at)}</td>
            <td>
              {client.active ? "активен" : "отключён"}
              {canManage && client.active && (
                <>
                  {" "}
                  <button onClick={() => onDeactivate(client)}>Отключить</button>
                </>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function NewClientForm({ api, onIssued }: { api: AdminApi; onIssued: (client: ApiClientCreated) => void }) {
  const [name, setName] = useState("");
  const [scopes, setScopes] = useState<ApiClientScope[]>([]);
  const [system, setSystem] = useState("");
  const [error, setError] = useState<ApiFailure | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const identity = system === "" ? null : (system as (typeof IDENTITY_SYSTEMS)[number]);
    const response = await api.createApiClient({
      name,
      scopes,
      identity_system: identity,
    });
    if (response.kind === "ok") {
      setError(null);
      setName("");
      setScopes([]);
      onIssued(response.data);
    } else {
      setError(response);
    }
  };
  const toggle = (scope: ApiClientScope) =>
    setScopes((current) => (current.includes(scope) ? current.filter((item) => item !== scope) : [...current, scope]));

  return (
    <form onSubmit={(event) => void submit(event)} aria-label="Новый клиент API">
      <h2>Выдать ключ</h2>
      <label>
        Название <input value={name} onChange={(event) => setName(event.target.value)} />
      </label>{" "}
      <label>
        От имени системы{" "}
        <select value={system} onChange={(event) => setSystem(event.target.value)}>
          <option value="">нет (без реакций от имени сотрудников)</option>
          {IDENTITY_SYSTEMS.map((value) => (
            <option key={value} value={value}>
              {value}
            </option>
          ))}
        </select>
      </label>
      <fieldset>
        <legend>Права</legend>
        {SCOPES.map((scope) => (
          <label key={scope}>
            <input type="checkbox" checked={scopes.includes(scope)} onChange={() => toggle(scope)} /> {scope}{" "}
          </label>
        ))}
      </fieldset>
      <ApiErrorView error={error} />
      <button type="submit" disabled={name.trim().length < 2 || scopes.length === 0}>
        Выдать ключ
      </button>
    </form>
  );
}
