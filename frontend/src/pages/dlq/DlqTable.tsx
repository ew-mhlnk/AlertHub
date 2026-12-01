// Таблица сообщений DLQ; у новых — кнопки «Повторить» и «Выбросить» с обязательной причиной.
import { RotateCwIcon, Trash2Icon } from "lucide-react";

import type { DlqMessage } from "../../api/admin";
import type { ApiFailure } from "../../api/http";
import { formatTime } from "../../components/alertLabels";
import { ReasonDialog } from "../../components/ReasonDialog";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../../components/ui/table";

const STATUS: Record<DlqMessage["status"], { label: string; variant: "warning" | "success" | "neutral" }> = {
  new: { label: "ждёт разбора", variant: "warning" },
  replayed: { label: "повторено", variant: "success" },
  discarded: { label: "выброшено", variant: "neutral" },
};

interface TableProps {
  items: DlqMessage[];
  canResolve: boolean;
  onResolve: (message: DlqMessage, action: "replay" | "discard", reason: string) => Promise<ApiFailure | null>;
}

export function DlqTable({ items, canResolve, onResolve }: TableProps) {
  if (items.length === 0) {
    return null;
  }
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Получено</TableHead>
          <TableHead>Источник</TableHead>
          <TableHead>Ошибка</TableHead>
          <TableHead>Начало сообщения</TableHead>
          <TableHead>Статус</TableHead>
          {canResolve && <TableHead />}
        </TableRow>
      </TableHeader>
      <TableBody>
        {items.map((message) => (
          <TableRow key={message.id} data-testid="dlq-row">
            <TableCell className="whitespace-nowrap text-xs">{formatTime(message.received_at)}</TableCell>
            <TableCell>
              <span className="font-medium">{message.source}</span>
              <p className="text-xs text-muted-foreground">{message.routing_key}</p>
            </TableCell>
            <TableCell className="max-w-64 text-destructive">{message.error}</TableCell>
            <TableCell className="max-w-72">
              <code className="line-clamp-2 font-mono text-xs break-all text-muted-foreground">
                {message.payload_preview ?? "скрыто"}
              </code>
            </TableCell>
            <TableCell>
              <Badge variant={STATUS[message.status].variant}>{STATUS[message.status].label}</Badge>
            </TableCell>
            {canResolve && (
              <TableCell className="text-right whitespace-nowrap">
                {message.status === "new" && <Actions message={message} onResolve={onResolve} />}
              </TableCell>
            )}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

function Actions({ message, onResolve }: { message: DlqMessage; onResolve: TableProps["onResolve"] }) {
  return (
    <>
      <ReasonDialog
        trigger={
          <Button variant="ghost" size="sm">
            <RotateCwIcon /> Повторить
          </Button>
        }
        title="Повторить обработку"
        description="Сообщение снова уйдёт в обработку. Сделайте это, когда причина ошибки исправлена."
        confirmLabel="Повторить"
        onConfirm={(reason) => onResolve(message, "replay", reason)}
      />
      <ReasonDialog
        trigger={
          <Button variant="ghost" size="sm" className="text-destructive">
            <Trash2Icon /> Выбросить
          </Button>
        }
        title="Выбросить сообщение"
        description="Сообщение не будет обработано. Причина сохранится в журнале аудита."
        confirmLabel="Выбросить"
        destructive
        onConfirm={(reason) => onResolve(message, "discard", reason)}
      />
    </>
  );
}
