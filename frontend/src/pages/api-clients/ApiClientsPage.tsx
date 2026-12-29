// Клиенты API: кто и с какими правами ходит в /api/v1, выдача и отключение ключей (ТЗ 7.2; AGENTS 4, п. 21).
// Ключ показывается один раз — сразу после выдачи; в БД хранится только его хэш.
import { KeyRoundIcon } from "lucide-react";
import { useMemo, useState } from "react";

import type { AdminApi, ApiClient, ApiClientCreated } from "../../api/admin";
import { formatTime } from "../../components/alertLabels";
import { EmptyState, LoadMore } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { ConfirmButton } from "../../components/ConfirmButton";
import { SecretOnce } from "../../components/SecretOnce";
import { Badge } from "../../components/ui/badge";
import { Card } from "../../components/ui/card";
import { toast } from "../../components/ui/sonner";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../../components/ui/table";
import { SortHead } from "../../components/SortHead";
import { NothingFound, TableSearch } from "../../components/TableSearch";
import { useTableView } from "../../components/useTableView";
import { allPages, usePagedList } from "../../components/usePagedList";
import { NewClientDialog } from "./NewClientDialog";
import { IDENTITY_SYSTEMS } from "./scopes";

interface ApiClientsPageProps {
  api: AdminApi;
  /** Выдавать и отключать ключи может только администратор. */
  canManage: boolean;
}

export function ApiClientsPage({ api, canManage }: ApiClientsPageProps) {
  const [version, setVersion] = useState(0);
  const [issued, setIssued] = useState<ApiClientCreated | null>(null);
  const load = useMemo(() => allPages<ApiClient>(api.listApiClients), [api, version]); // eslint-disable-line react-hooks/exhaustive-deps
  const list = usePagedList<ApiClient>(load);

  const deactivate = async (client: ApiClient) => {
    const response = await api.deactivateApiClient(client.id);
    if (response.kind === "error") {
      toast.error(response.message);
      return;
    }
    toast.success(`Ключ «${client.name}» отключён`);
    setVersion((value) => value + 1);
  };

  return (
    <>
      <PageHeader
        title="Клиенты API"
        description="Внешние системы, которым разрешено обращаться к Alert Hub. У каждой свой ключ и свой набор прав."
        actions={
          canManage && (
            <NewClientDialog
              api={api}
              onIssued={(client) => {
                setIssued(client);
                setVersion((value) => value + 1);
              }}
            />
          )
        }
      />
      {issued !== null && (
        <SecretOnce
          title={`Ключ для «${issued.name}»`}
          hint="Скопируйте его сейчас и передайте разработчикам системы: больше он показан не будет."
          value={issued.api_key}
          testId="issued-key"
        />
      )}
      <Card className="overflow-hidden">
        {list.error !== null && (
          <p role="alert" className="px-5 py-4 text-sm text-destructive">
            {list.error}
          </p>
        )}
        <ClientsTable items={list.items} canManage={canManage} onDeactivate={(client) => void deactivate(client)} />
        {!list.loading && list.error === null && list.items.length === 0 && (
          <EmptyState icon={KeyRoundIcon} title="Клиентов пока нет">
            Выдайте ключ, чтобы внешняя система могла присылать события или читать алерты.
          </EmptyState>
        )}
        <LoadMore loading={list.loading} hasMore={list.hasMore} onMore={list.loadMore} />
      </Card>
    </>
  );
}

interface TableProps {
  items: ApiClient[];
  canManage: boolean;
  onDeactivate: (client: ApiClient) => void;
}

function systemLabel(value: string | null | undefined): string | undefined {
  return IDENTITY_SYSTEMS.find((item) => item.value === value)?.label;
}

function ClientsTable({ items, canManage, onDeactivate }: TableProps) {
  const view = useTableView(items, {
    columns: {
      name: (client) => client.name,
      scopes: (client) => client.scopes.join(" "),
      system: (client) => systemLabel(client.identity_system),
      created: (client) => client.created_at,
      active: (client) => (client.active ? 0 : 1),
    },
    search: (client) => [client.name, ...client.scopes, systemLabel(client.identity_system)].join(" "),
  });
  if (items.length === 0) {
    return null;
  }
  return (
    <>
      <TableSearch placeholder="Название, право или система" value={view.query} onChange={view.onQuery} />
      <Table>
        <TableHeader>
          <TableRow>
            <SortHead field="name" sorting={view}>
              Название
            </SortHead>
            <SortHead field="scopes" sorting={view}>
              Права
            </SortHead>
            <SortHead field="system" sorting={view}>
              От имени системы
            </SortHead>
            <SortHead field="created" sorting={view} descFirst>
              Создан
            </SortHead>
            <SortHead field="active" sorting={view}>
              Состояние
            </SortHead>
            {canManage && <TableHead />}
          </TableRow>
        </TableHeader>
        <TableBody>
          {view.rows.map(({ item: client }) => (
            <ClientRow key={client.id} client={client} canManage={canManage} onDeactivate={onDeactivate} />
          ))}
        </TableBody>
      </Table>
      {view.rows.length === 0 && <NothingFound />}
    </>
  );
}

function ClientRow({ client, canManage, onDeactivate }: Omit<TableProps, "items"> & { client: ApiClient }) {
  return (
    <TableRow data-testid="api-client-row">
      <TableCell className="font-medium">{client.name}</TableCell>
      <TableCell>
        <div className="flex max-w-md flex-wrap gap-1">
          {client.scopes.map((scope) => (
            <Badge key={scope} variant="neutral" className="font-mono">
              {scope}
            </Badge>
          ))}
        </div>
      </TableCell>
      <TableCell>{systemLabel(client.identity_system) ?? "—"}</TableCell>
      <TableCell className="text-xs text-muted-foreground">{formatTime(client.created_at)}</TableCell>
      <TableCell>
        <Badge variant={client.active ? "success" : "neutral"}>{client.active ? "активен" : "отключён"}</Badge>
      </TableCell>
      {canManage && (
        <TableCell className="text-right">
          {client.active && (
            <ConfirmButton
              label="Отключить"
              title={`Отключить ключ «${client.name}»?`}
              description="Система с этим ключом сразу перестанет получать доступ. Отменить нельзя: понадобится новый ключ."
              onConfirm={() => onDeactivate(client)}
            />
          )}
        </TableCell>
      )}
    </TableRow>
  );
}
