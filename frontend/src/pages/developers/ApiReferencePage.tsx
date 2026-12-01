// «Справочник API»: все методы Alert Hub из контракта openapi.yaml, с примерами и отправкой запроса прямо отсюда.
import { DownloadIcon, SearchIcon } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import { ApiErrorView } from "../../components/ApiErrorView";
import { Loading } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { Input } from "../../components/ui/input";
import { cn } from "../../lib/utils";
import { MethodBadge, OperationPanel } from "./OperationPanel";
import { parseContract, type Operation } from "./openapi";
import { QuickStart } from "./QuickStart";

const CONTRACT_URL = "/api/v1/openapi.yaml";

export function ApiReferencePage() {
  const [operations, setOperations] = useState<Operation[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState("");
  const [selected, setSelected] = useState<string>("postEvent");
  const [apiKey, setApiKey] = useState("");
  useEffect(() => {
    void fetch(CONTRACT_URL)
      .then((response) => (response.ok ? response.text() : Promise.reject(new Error(`HTTP ${response.status}`))))
      .then((text) => setOperations(parseContract(text)))
      .catch((reason: unknown) => setError(`Не удалось загрузить контракт: ${String(reason)}`));
  }, []);
  const visible = useMemo(() => {
    const needle = filter.trim().toLowerCase();
    return (operations ?? []).filter((item) =>
      `${item.method} ${item.path} ${item.summary} ${item.tag}`.toLowerCase().includes(needle),
    );
  }, [operations, filter]);
  const current = operations?.find((item) => item.id === selected) ?? operations?.[0];
  return (
    <>
      <PageHeader
        title="Справочник API"
        description="Все методы Alert Hub. Описание берётся из контракта, поэтому всегда совпадает с тем, что умеет сервер."
        actions={
          <Button variant="outline" asChild>
            <a href={CONTRACT_URL} download="alerthub-openapi.yaml">
              <DownloadIcon /> Скачать openapi.yaml
            </a>
          </Button>
        }
      />
      <QuickStart />
      {error !== null && <ApiErrorView error={{ message: error }} />}
      {operations === null && error === null && <Loading />}
      {operations !== null && (
        <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
          <Card className="h-fit overflow-hidden p-2">
            <div className="relative mb-2">
              <SearchIcon className="absolute top-2.5 left-2.5 size-4 text-muted-foreground" />
              <Input
                className="pl-8"
                placeholder="Найти метод"
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
              />
            </div>
            <OperationList items={visible} selected={current?.id} onSelect={setSelected} />
          </Card>
          {current !== undefined && <OperationPanel operation={current} apiKey={apiKey} onApiKey={setApiKey} />}
        </div>
      )}
    </>
  );
}

interface ListProps {
  items: Operation[];
  selected: string | undefined;
  onSelect: (id: string) => void;
}

function OperationList({ items, selected, onSelect }: ListProps) {
  const tags = [...new Set(items.map((item) => item.tag))];
  return (
    <nav className="max-h-[70vh] overflow-auto">
      {tags.map((tag) => (
        <div key={tag} className="mb-2">
          <div className="px-2 py-1 text-xs font-semibold text-muted-foreground uppercase">{tag}</div>
          {items
            .filter((item) => item.tag === tag)
            .map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => onSelect(item.id)}
                className={cn(
                  "flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-xs hover:bg-accent",
                  item.id === selected && "bg-accent font-medium",
                )}
              >
                <MethodBadge method={item.method} />
                <span className="truncate font-mono">{item.path.replace("/api/v1", "")}</span>
              </button>
            ))}
        </div>
      ))}
    </nav>
  );
}
