// «Шаблоны сообщений»: тексты уведомлений по типу алерта и каналу (справочник notification_templates, FR-53).
import { MessageSquareTextIcon, PencilIcon, PlusIcon, Trash2Icon } from "lucide-react";
import { useState } from "react";

import type { AdminApi } from "../../api/admin";
import { ApiErrorView } from "../../components/ApiErrorView";
import { EmptyState, Loading } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../../components/ui/table";
import { SortHead } from "../../components/SortHead";
import { NothingFound, TableSearch } from "../../components/TableSearch";
import { useTableView } from "../../components/useTableView";
import { CHANNEL_LABELS, type AlertTypeRecord, type TemplateRecord } from "./model";
import { SaveBar } from "./SaveBar";
import { PURPOSE_LABELS, TemplateDialog } from "./TemplateDialog";
import { useDirectoryDraft } from "./useDirectoryDraft";

type Editing = { index: number | null; template: TemplateRecord };

export function TemplatesPage({ api, canEdit }: { api: AdminApi; canEdit: boolean }) {
  const templates = useDirectoryDraft<TemplateRecord>(api, "notification_templates");
  const types = useDirectoryDraft<AlertTypeRecord>(api, "alert_types");
  const [editing, setEditing] = useState<Editing | null>(null);
  const titles = new Map((types.items ?? []).map((type) => [type.code, type.title]));

  const apply = (template: TemplateRecord) => {
    templates.setItems((items) =>
      editing?.index == null
        ? [...items, template]
        : items.map((item, index) => (index === editing.index ? template : item)),
    );
    setEditing(null);
  };
  const remove = (index: number) => templates.setItems((items) => items.filter((_, position) => position !== index));

  return (
    <>
      <PageHeader
        title="Шаблоны сообщений"
        description="Тексты уведомлений. Шаблон без типа используется для всех алертов, у которых нет своего."
        actions={
          canEdit && (
            <Button
              onClick={() => setEditing({ index: null, template: { channel: "telegram", purpose: "alert", body: "" } })}
            >
              <PlusIcon /> Новый шаблон
            </Button>
          )
        }
      />
      <ApiErrorView error={templates.loadError} />
      {templates.items === null && <Loading />}
      {templates.items !== null && (
        <Card className="overflow-hidden">
          {templates.items.length === 0 && <EmptyState icon={MessageSquareTextIcon} title="Шаблонов нет" />}
          <TemplatesTable
            items={templates.items}
            titles={titles}
            canEdit={canEdit}
            onEdit={(index) => setEditing({ index, template: templates.items?.[index] as TemplateRecord })}
            onRemove={remove}
          />
        </Card>
      )}
      {editing !== null && (
        <TemplateDialog
          template={editing.template}
          types={types.items ?? []}
          readOnly={!canEdit}
          onClose={() => setEditing(null)}
          onApply={apply}
        />
      )}
      <SaveBar dirty={templates.dirty} canEdit={canEdit} onSave={templates.save} onReset={templates.reset} />
    </>
  );
}

interface TableProps {
  items: TemplateRecord[];
  titles: Map<string, string>;
  canEdit: boolean;
  onEdit: (index: number) => void;
  onRemove: (index: number) => void;
}

function TemplatesTable({ items, titles, canEdit, onEdit, onRemove }: TableProps) {
  const type = ({ alert_type_code: code }: TemplateRecord) => (code ? (titles.get(code) ?? code) : "все типы");
  const purpose = (template: TemplateRecord) => PURPOSE_LABELS[template.purpose ?? "alert"];
  const channel = (template: TemplateRecord) => CHANNEL_LABELS[template.channel];
  const view = useTableView(items, {
    columns: { type, purpose, channel, text: (template) => template.subject || template.body },
    search: (template) =>
      [type(template), purpose(template), channel(template), template.subject, template.body].join(" "),
  });
  if (items.length === 0) {
    return null;
  }
  return (
    <>
      <TableSearch placeholder="Алерт, канал или слова из текста" value={view.query} onChange={view.onQuery} />
      <Table>
        <TableHeader>
          <TableRow>
            <SortHead field="type" sorting={view}>
              Для алерта
            </SortHead>
            <SortHead field="purpose" sorting={view}>
              Когда
            </SortHead>
            <SortHead field="channel" sorting={view}>
              Канал
            </SortHead>
            <SortHead field="text" sorting={view} className="w-full">
              Текст
            </SortHead>
            <TableHead />
          </TableRow>
        </TableHeader>
        <TableBody>
          {view.rows.map(({ item: template, index }) => (
            <TableRow key={index} data-testid="template-row">
              <TableCell className="max-w-72 truncate">
                {template.alert_type_code ? type(template) : <Badge variant="neutral">{type(template)}</Badge>}
              </TableCell>
              <TableCell className="whitespace-nowrap">{purpose(template)}</TableCell>
              <TableCell className="whitespace-nowrap">{channel(template)}</TableCell>
              <TableCell className="max-w-0 truncate text-muted-foreground">
                {template.subject || template.body}
              </TableCell>
              <TableCell className="text-right whitespace-nowrap">
                <RowActions canEdit={canEdit} onEdit={() => onEdit(index)} onRemove={() => onRemove(index)} />
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {view.rows.length === 0 && <NothingFound />}
    </>
  );
}

interface RowActionsProps {
  canEdit: boolean;
  onEdit: () => void;
  onRemove: () => void;
}

function RowActions({ canEdit, onEdit, onRemove }: RowActionsProps) {
  return (
    <>
      <Button variant="ghost" size="icon-sm" aria-label="Изменить" onClick={onEdit}>
        <PencilIcon />
      </Button>
      {canEdit && (
        <Button variant="ghost" size="icon-sm" aria-label="Удалить" onClick={onRemove}>
          <Trash2Icon />
        </Button>
      )}
    </>
  );
}
