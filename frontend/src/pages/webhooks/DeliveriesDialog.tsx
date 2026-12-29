// Журнал отправок одной подписки и пробный запрос: разработчик получателя видит, дошло ли и что ответил его сервер.
import { SendIcon } from "lucide-react";
import { useCallback, useState } from "react";

import type { AdminApi, WebhookSubscription } from "../../api/admin";
import type { DeliverySortField, TestResult, WebhookDelivery } from "../../api/console";
import { formatTime } from "../../components/alertLabels";
import { EmptyState, LoadMore } from "../../components/ListState";
import { Badge, type BadgeVariant } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "../../components/ui/dialog";
import { toast } from "../../components/ui/sonner";
import { Table, TableBody, TableCell, TableHeader, TableRow } from "../../components/ui/table";
import { SortHead } from "../../components/SortHead";
import type { Sort, Sorting } from "../../components/sorting";
import { usePagedList } from "../../components/usePagedList";

const STATUS: Record<WebhookDelivery["status"], { label: string; variant: BadgeVariant }> = {
  pending: { label: "в очереди", variant: "neutral" },
  running: { label: "отправляется", variant: "warning" },
  done: { label: "доставлено", variant: "success" },
  failed: { label: "не доставлено", variant: "danger" },
  cancelled: { label: "отменено", variant: "neutral" },
};

interface DeliveriesDialogProps {
  api: AdminApi;
  subscription: WebhookSubscription;
  onClose: () => void;
}

export function DeliveriesDialog({ api, subscription, onClose }: DeliveriesDialogProps) {
  const [sort, onSort] = useState<Sort<DeliverySortField> | null>(null);
  const load = useCallback(
    (cursor: string | null) => api.listWebhookDeliveries(subscription.id, cursor, sort),
    [api, subscription.id, sort],
  );
  const list = usePagedList<WebhookDelivery>(load);
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>Отправки</DialogTitle>
          <DialogDescription className="font-mono text-xs">{subscription.url}</DialogDescription>
        </DialogHeader>
        {subscription.active && <TestButton api={api} subscriptionId={subscription.id} />}
        <div className="max-h-96 overflow-auto rounded-md border">
          {(list.loading || list.items.length > 0) && <DeliveriesTable items={list.items} sorting={{ sort, onSort }} />}
          {!list.loading && list.items.length === 0 && <EmptyState icon={SendIcon} title="Отправок ещё не было" />}
          {list.error !== null && <p className="px-4 py-3 text-sm text-destructive">{list.error}</p>}
          <LoadMore loading={list.loading} hasMore={list.hasMore} onMore={list.loadMore} />
        </div>
      </DialogContent>
    </Dialog>
  );
}

function DeliveriesTable({ items, sorting }: { items: WebhookDelivery[]; sorting: Sorting<DeliverySortField> }) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <SortHead field="created_at" sorting={sorting} descFirst>
            Когда
          </SortHead>
          <SortHead field="event_type" sorting={sorting}>
            Событие
          </SortHead>
          <SortHead field="attempts" sorting={sorting} descFirst>
            Попыток
          </SortHead>
          <SortHead field="status" sorting={sorting}>
            Итог
          </SortHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {items.map((delivery) => (
          <TableRow key={delivery.id} data-testid="delivery-row">
            <TableCell className="text-xs text-muted-foreground">{formatTime(delivery.created_at)}</TableCell>
            <TableCell className="font-mono text-xs">{delivery.event_type ?? "—"}</TableCell>
            <TableCell>{delivery.attempts}</TableCell>
            <TableCell className="whitespace-normal">
              <Badge variant={STATUS[delivery.status].variant}>{STATUS[delivery.status].label}</Badge>
              {delivery.last_error !== null && <p className="mt-1 text-xs text-destructive">{delivery.last_error}</p>}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

function TestButton({ api, subscriptionId }: { api: AdminApi; subscriptionId: string }) {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<TestResult | null>(null);
  const send = async () => {
    setBusy(true);
    const response = await api.testWebhook(subscriptionId);
    setBusy(false);
    if (response.kind === "error") {
      toast.error(response.message);
      return;
    }
    setResult(response.data);
  };
  const code = result?.status_code == null ? "" : ` (HTTP ${result.status_code})`;
  return (
    <div className="flex flex-wrap items-center gap-3">
      <Button variant="outline" disabled={busy} onClick={() => void send()}>
        <SendIcon /> Отправить тестовое событие
      </Button>
      {result !== null && (
        <Badge variant={result.delivered ? "success" : "danger"} className="whitespace-normal">
          {result.delivered ? `Сервер принял${code}` : `Не дошло${code}: ${result.error ?? "нет ответа"}`}
        </Badge>
      )}
      <span className="text-xs text-muted-foreground">Событие ping с заголовком X-AlertHub-Test: 1</span>
    </div>
  );
}
