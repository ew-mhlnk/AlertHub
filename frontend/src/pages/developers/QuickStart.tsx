// Три шага для разработчика внешней системы: получить ключ, отправить событие, подписаться на webhooks.
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";

const CURL = `curl -X POST ${window.location.origin}/api/v1/events \\
  -H "X-Api-Key: <ключ из раздела «Клиенты API»>" \\
  -H "Idempotency-Key: $(uuidgen)" \\
  -H "Content-Type: application/json" \\
  -d '{"event_id":"42","source":"truckoffice","type":"unit.maintenance_started",
       "occurred_at":"2026-01-01T08:00:00Z","subject":{"kind":"unit","id":"PFT-0001"},"payload":{}}'`;

const STEPS = [
  { title: "Ключ", text: "Администратор выдаёт ключ в разделе «Клиенты API» и отмечает, что системе можно делать." },
  {
    title: "Запрос",
    text: "Ключ передаётся в заголовке X-Api-Key. Для POST добавьте Idempotency-Key, повтор не задвоит действие.",
  },
  {
    title: "Обратная связь",
    text: "Чтобы узнавать об алертах сразу, добавьте адрес в разделе «Webhooks» и проверьте тестовой отправкой.",
  },
];

export function QuickStart() {
  return (
    <Card className="mb-4">
      <CardHeader>
        <CardTitle>Как подключить систему</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-4">
        <ol className="grid gap-3 sm:grid-cols-3">
          {STEPS.map((step, index) => (
            <li key={step.title} className="text-sm">
              <div className="font-medium">
                {index + 1}. {step.title}
              </div>
              <p className="text-muted-foreground">{step.text}</p>
            </li>
          ))}
        </ol>
        <pre className="overflow-auto rounded-md bg-muted p-3 font-mono text-xs">{CURL}</pre>
      </CardContent>
    </Card>
  );
}
