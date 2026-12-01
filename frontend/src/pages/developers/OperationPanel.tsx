// Описание одного метода API: параметры, права ключа, ответы и форма «Попробовать».
import { Badge, type BadgeVariant } from "../../components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../../components/ui/card";
import type { Operation } from "./openapi";
import { TryIt } from "./TryIt";

const METHOD_VARIANTS: Record<string, BadgeVariant> = {
  GET: "default",
  POST: "success",
  PUT: "warning",
  DELETE: "danger",
};

export function MethodBadge({ method }: { method: string }) {
  return (
    <Badge variant={METHOD_VARIANTS[method] ?? "neutral"} className="w-14 justify-center font-mono text-[10px]">
      {method}
    </Badge>
  );
}

interface OperationPanelProps {
  operation: Operation;
  apiKey: string;
  onApiKey: (value: string) => void;
}

export function OperationPanel({ operation, apiKey, onApiKey }: OperationPanelProps) {
  const parameters = operation.parameters.filter((item) => item.in !== "header");
  return (
    <Card className="min-w-0">
      <CardHeader>
        <div className="flex items-center gap-2">
          <MethodBadge method={operation.method} />
          <code className="truncate text-sm">{operation.path}</code>
        </div>
        <CardTitle className="mt-2">{operation.summary}</CardTitle>
        {operation.description !== "" && <CardDescription>{operation.description}</CardDescription>}
      </CardHeader>
      <CardContent className="grid gap-4 text-sm">
        {operation.scope !== null && (
          <p>
            Право ключа:{" "}
            <Badge variant="outline" className="font-mono">
              {operation.scope}
            </Badge>
          </p>
        )}
        {parameters.length > 0 && (
          <dl className="grid gap-1.5">
            {parameters.map((item) => (
              <div key={`${item.in}-${item.name}`} className="flex gap-2">
                <dt className="w-40 shrink-0 font-mono text-xs">
                  {item.name}
                  {item.required && <span className="text-destructive">*</span>}
                </dt>
                <dd className="text-muted-foreground">{item.description || (item.in === "path" ? "в адресе" : "")}</dd>
              </div>
            ))}
          </dl>
        )}
        <div className="flex flex-wrap gap-1.5">
          {operation.responses.map((item) => (
            <Badge key={item.code} variant={item.code.startsWith("2") ? "success" : "neutral"} title={item.description}>
              {item.code}
            </Badge>
          ))}
        </div>
        <TryIt key={operation.id} operation={operation} apiKey={apiKey} onApiKey={onApiKey} />
      </CardContent>
    </Card>
  );
}
