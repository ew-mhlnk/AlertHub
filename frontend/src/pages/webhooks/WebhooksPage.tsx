// Подписки webhooks: куда Alert Hub отправляет события алертов (ТЗ 7.2; AGENTS 4, п. 28).
// Адрес — только https; секрет подписи HMAC показывается один раз, сразу после создания подписки.
import { useCallback, useState, type FormEvent } from "react";

import type { AdminApi, WebhookCreated, WebhookEventType, WebhookSubscription } from "../../api/admin";
import type { ApiFailure } from "../../api/http";
import { formatTime } from "../../components/alertLabels";
import { ApiErrorView } from "../../components/ApiErrorView";
import { usePagedList } from "../../components/usePagedList";

const EVENTS: { value: WebhookEventType; label: string }[] = [
  { value: "alert.created", label: "алерт создан" },
  { value: "alert.reacted", label: "реакция на алерт" },
  { value: "alert.escalated", label: "эскалация" },
  { value: "alert.resolved", label: "алерт закрыт" },
  { value: "alert.auto_resolved", label: "алерт закрылся сам" },
];

export function WebhooksPage({ api }: { api: AdminApi }) {
  const [version, setVersion] = useState(0);
  const [created, setCreated] = useState<WebhookCreated | null>(null);
  const [error, setError] = useState<ApiFailure | null>(null);
  const load = useCallback((cursor: string | null) => api.listWebhooks(cursor), [api, version]); // eslint-disable-line react-hooks/exhaustive-deps
  const list = usePagedList<WebhookSubscription>(load);

  const remove = async (subscription: WebhookSubscription) => {
    const response = await api.deleteWebhook(subscription.id);
    setError(response.kind === "ok" ? null : response);
    setVersion((value) => value + 1);
  };

  return (
    <main>
      <h1>Подписки webhooks</h1>
      {created !== null && (
        <section role="status">
          <h2>Секрет подписи для {created.url}</h2>
          <p>
            Передайте его получателю сейчас: больше он показан не будет. Им проверяется заголовок X-AlertHub-Signature.
          </p>
          <code data-testid="webhook-secret">{created.secret}</code>
        </section>
      )}
      <NewSubscriptionForm
        api={api}
        onCreated={(subscription) => {
          setCreated(subscription);
          setVersion((value) => value + 1);
        }}
      />
      <ApiErrorView error={error} />
      {list.error !== null && <p role="alert">{list.error}</p>}
      <WebhooksTable items={list.items} onRemove={(subscription) => void remove(subscription)} />
      {!list.loading && list.error === null && list.items.length === 0 && <p>Подписок нет</p>}
      {list.loading && <p>Загрузка…</p>}
      {list.hasMore && !list.loading && <button onClick={list.loadMore}>Показать ещё</button>}
    </main>
  );
}

function WebhooksTable(props: { items: WebhookSubscription[]; onRemove: (subscription: WebhookSubscription) => void }) {
  const { items, onRemove } = props;
  return (
    <table>
      <thead>
        <tr>
          <th>Адрес</th>
          <th>События</th>
          <th>Создана</th>
          <th>Состояние</th>
        </tr>
      </thead>
      <tbody>
        {items.map((subscription) => (
          <tr key={subscription.id} data-testid="webhook-row">
            <td>{subscription.url}</td>
            <td>{subscription.events.join(", ")}</td>
            <td>{formatTime(subscription.created_at)}</td>
            <td>
              {subscription.active ? "активна" : "удалена"}
              {subscription.active && (
                <>
                  {" "}
                  <button onClick={() => onRemove(subscription)}>Удалить</button>
                </>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function NewSubscriptionForm({ api, onCreated }: { api: AdminApi; onCreated: (created: WebhookCreated) => void }) {
  const [url, setUrl] = useState("https://");
  const [events, setEvents] = useState<WebhookEventType[]>(["alert.created"]);
  const [error, setError] = useState<ApiFailure | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const response = await api.createWebhook({ url, events });
    if (response.kind === "ok") {
      setError(null);
      setUrl("https://");
      onCreated(response.data);
    } else {
      setError(response);
    }
  };
  const toggle = (value: WebhookEventType) =>
    setEvents((current) => (current.includes(value) ? current.filter((item) => item !== value) : [...current, value]));

  return (
    <form onSubmit={(event) => void submit(event)} aria-label="Новая подписка">
      <h2>Новая подписка</h2>
      <label>
        Адрес <input value={url} onChange={(event) => setUrl(event.target.value)} size={60} />
      </label>
      <fieldset>
        <legend>События</legend>
        {EVENTS.map(({ value, label }) => (
          <label key={value}>
            <input type="checkbox" checked={events.includes(value)} onChange={() => toggle(value)} /> {label}{" "}
          </label>
        ))}
      </fieldset>
      <ApiErrorView error={error} />
      <button type="submit" disabled={!url.startsWith("https://") || events.length === 0}>
        Создать подписку
      </button>
    </form>
  );
}
