// «Попробовать»: настоящий запрос к API с ключом клиента. Ключ живёт только в памяти этой вкладки.
import { PlayIcon } from "lucide-react";
import { useState } from "react";

import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Input, Label, NativeSelect, Textarea } from "../../components/ui/input";
import type { Operation } from "./openapi";
import { EVENT_PRESETS } from "./presets";

interface TryItProps {
  operation: Operation;
  apiKey: string;
  onApiKey: (value: string) => void;
}

const pretty = (value: unknown) => JSON.stringify(value, null, 2);

export function TryIt({ operation, apiKey, onApiKey }: TryItProps) {
  const isEvents = operation.path === "/api/v1/events" && operation.method === "POST";
  const [values, setValues] = useState<Record<string, string>>({});
  const [body, setBody] = useState(() =>
    isEvents ? pretty(EVENT_PRESETS[0]?.body()) : operation.body === undefined ? "" : pretty(operation.body),
  );
  const [result, setResult] = useState<{ status: number; text: string } | null>(null);
  const fields = operation.parameters.filter((item) => item.in === "path" || item.in === "query");
  const send = async () => {
    const response = await fetch(buildUrl(operation, values), {
      method: operation.method,
      headers: headers(operation, apiKey, body),
      body: body.trim() === "" || operation.method === "GET" ? null : body,
    });
    const text = await response.text();
    setResult({ status: response.status, text: formatBody(text) });
  };
  return (
    <section className="grid gap-3 border-t pt-4">
      <h3 className="font-semibold">Попробовать</h3>
      <Label>
        Ключ API (X-Api-Key)
        <Input type="password" value={apiKey} onChange={(event) => onApiKey(event.target.value)} />
      </Label>
      {fields.map((item) => (
        <Label key={item.name}>
          <span className="font-mono text-xs">{item.name}</span>
          <Input
            value={values[item.name] ?? ""}
            onChange={(e) => setValues({ ...values, [item.name]: e.target.value })}
          />
        </Label>
      ))}
      {isEvents && (
        <NativeSelect
          aria-label="Готовое событие"
          onChange={(e) => setBody(pretty(EVENT_PRESETS[Number(e.target.value)]?.body()))}
        >
          {EVENT_PRESETS.map((preset, index) => (
            <option key={preset.label} value={index}>
              Пример: {preset.label}
            </option>
          ))}
        </NativeSelect>
      )}
      {operation.method !== "GET" && operation.method !== "DELETE" && (
        <Textarea
          className="min-h-40 font-mono text-xs"
          value={body}
          onChange={(event) => setBody(event.target.value)}
        />
      )}
      <Button className="w-fit" disabled={apiKey.trim() === ""} onClick={() => void send()}>
        <PlayIcon /> Отправить запрос
      </Button>
      {result !== null && <ResultView status={result.status} text={result.text} />}
    </section>
  );
}

function buildUrl(operation: Operation, values: Record<string, string>): string {
  let path = operation.path;
  const search = new URLSearchParams();
  for (const item of operation.parameters) {
    const value = values[item.name]?.trim() ?? "";
    if (item.in === "path") {
      path = path.replace(`{${item.name}}`, encodeURIComponent(value));
    } else if (item.in === "query" && value !== "") {
      search.set(item.name, value);
    }
  }
  const query = search.toString();
  return query === "" ? path : `${path}?${query}`;
}

function headers(operation: Operation, apiKey: string, body: string): Record<string, string> {
  const result: Record<string, string> = { Accept: "application/json", "X-Api-Key": apiKey.trim() };
  if (body.trim() !== "" && operation.method !== "GET") {
    result["Content-Type"] = "application/json";
  }
  if (operation.method === "POST") {
    result["Idempotency-Key"] = crypto.randomUUID();
  }
  return result;
}

function formatBody(text: string): string {
  try {
    return pretty(JSON.parse(text));
  } catch {
    return text;
  }
}

function ResultView({ status, text }: { status: number; text: string }) {
  return (
    <div className="grid gap-2">
      <Badge variant={status < 400 ? "success" : "danger"} className="w-fit">
        HTTP {status}
      </Badge>
      <pre className="max-h-80 overflow-auto rounded-md bg-muted p-3 font-mono text-xs">{text}</pre>
    </div>
  );
}
