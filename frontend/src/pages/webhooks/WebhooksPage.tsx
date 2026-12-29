// Подписки webhooks: куда Alert Hub отправляет события алертов (ТЗ 7.2; AGENTS 4, п. 28).
// Адрес — только https; секрет подписи HMAC показывается один раз, сразу после создания подписки.
import { HistoryIcon, WebhookIcon } from "lucide-react";
import { useMemo, useState } from "react";

import type { AdminApi, WebhookCreated, WebhookSubscription } from "../../api/admin";
import { formatTime } from "../../components/alertLabels";
import { ConfirmButton } from "../../components/ConfirmButton";
import { EmptyState, LoadMore } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { SecretOnce } from "../../components/SecretOnce";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { toast } from "../../components/ui/sonner";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../../components/ui/table";
import { SortHead } from "../../components/SortHead";
import { NothingFound, TableSearch } from "../../components/TableSearch";
import { useTableView } from "../../components/useTableView";
import { allPages, usePagedList } from "../../components/usePagedList";
import { DeliveriesDialog } from "./DeliveriesDialog";
import { NewWebhookDialog, WEBHOOK_EVENTS } from "./NewWebhookDialog";

export function WebhooksPage({ api }: { api: AdminApi }) {
  const [version, setVersion] = useState(0);
  const [created, setCreated] = useState<WebhookCreated | null>(null);
  const [opened, setOpened] = useState<WebhookSubscription | null>(null);
  const load = useMemo(() => allPages<WebhookSubscription>(api.listWebhooks), [api, version]); // eslint-disable-line react-hooks/exhaustive-deps
  const list = usePagedList<WebhookSubscription>(load);

  const remove = async (subscription: WebhookSubscription) => {
    const response = await api.deleteWebhook(subscription.id);
    if (response.kind === "error") {
      toast.error(response.message);
      return;
    }
    toast.success("Подписка удалена");
    setVersion((value) => value + 1);
  };

  return (
    <>
      <PageHeader
        title="Webhooks"
        description="Адреса внешних систем, куда Alert Hub сам отправляет события алертов. Каждый запрос подписан секретом (заголовок X-AlertHub-Signature)."
        actions={
          <NewWebhookDialog
            api={api}
            onCreated={(subscription) => {
              setCreated(subscription);
              setVersion((value) => value + 1);
            }}
          />
        }
      />
      {created !== null && (
        <SecretOnce
          title={`Секрет подписи для ${created.url}`}
          hint="Передайте его получателю сейчас: больше он показан не будет."
          value={created.secret}
          testId="webhook-secret"
        />
      )}
      <Card className="overflow-hidden">
        {list.error !== null && (
          <p role="alert" className="px-5 py-4 text-sm text-destructive">
            {list.error}
          </p>
        )}
        <WebhooksTable items={list.items} onOpen={setOpened} onRemove={(subscription) => void remove(subscription)} />
        {!list.loading && list.error === null && list.items.length === 0 && (
          <EmptyState icon={WebhookIcon} title="Подписок нет">
            Добавьте адрес, и внешняя система будет узнавать о новых алертах сразу.
          </EmptyState>
        )}
        <LoadMore loading={list.loading} hasMore={list.hasMore} onMore={list.loadMore} />
      </Card>
      {opened !== null && <DeliveriesDialog api={api} subscription={opened} onClose={() => setOpened(null)} />}
    </>
  );
}

interface TableProps {
  items: WebhookSubscription[];
  onOpen: (subscription: WebhookSubscription) => void;
  onRemove: (subscription: WebhookSubscription) => void;
}

function eventLabel(value: string): string {
  return WEBHOOK_EVENTS.find((item) => item.value === value)?.label ?? value;
}

function WebhooksTable({ items, onOpen, onRemove }: TableProps) {
  const view = useTableView(items, {
    columns: {
      url: (subscription) => subscription.url,
      events: (subscription) => subscription.events.map(eventLabel).join(" "),
      created: (subscription) => subscription.created_at,
      active: (subscription) => (subscription.active ? 0 : 1),
    },
    search: (subscription) => [subscription.url, ...subscription.events.map(eventLabel)].join(" "),
  });
  if (items.length === 0) {
    return null;
  }
  return (
    <>
      <TableSearch placeholder="Адрес или событие" value={view.query} onChange={view.onQuery} />
      <Table>
        <TableHeader>
          <TableRow>
            <SortHead field="url" sorting={view}>
              Адрес
            </SortHead>
            <SortHead field="events" sorting={view}>
              События
            </SortHead>
            <SortHead field="created" sorting={view} descFirst>
              Создана
            </SortHead>
            <SortHead field="active" sorting={view}>
              Состояние
            </SortHead>
            <TableHead />
          </TableRow>
        </TableHeader>
        <TableBody>
          {view.rows.map(({ item: subscription }) => (
            <WebhookRow key={subscription.id} subscription={subscription} onOpen={onOpen} onRemove={onRemove} />
          ))}
        </TableBody>
      </Table>
      {view.rows.length === 0 && <NothingFound />}
    </>
  );
}

function WebhookRow({
  subscription,
  onOpen,
  onRemove,
}: Omit<TableProps, "items"> & { subscription: WebhookSubscription }) {
  return (
    <TableRow data-testid="webhook-row">
      <TableCell className="max-w-72 truncate font-mono text-xs">{subscription.url}</TableCell>
      <TableCell>
        <div className="flex max-w-md flex-wrap gap-1">
          {subscription.events.map((event) => (
            <Badge key={event} variant="neutral">
              {eventLabel(event)}
            </Badge>
          ))}
        </div>
      </TableCell>
      <TableCell className="text-xs text-muted-foreground">{formatTime(subscription.created_at)}</TableCell>
      <TableCell>
        <Badge variant={subscription.active ? "success" : "neutral"}>
          {subscription.active ? "активна" : "удалена"}
        </Badge>
      </TableCell>
      <TableCell className="text-right whitespace-nowrap">
        <Button variant="ghost" size="sm" onClick={() => onOpen(subscription)}>
          <HistoryIcon /> Отправки
        </Button>
        {subscription.active && (
          <ConfirmButton
            label="Удалить"
            title="Удалить подписку?"
            description={`События перестанут уходить на ${subscription.url}.`}
            onConfirm={() => onRemove(subscription)}
          />
        )}
      </TableCell>
    </TableRow>
  );
}
