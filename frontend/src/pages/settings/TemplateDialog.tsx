// Окно шаблона: для какого алерта и канала, тема, текст с подстановками и предпросмотр.
import { useRef, useState } from "react";

import { Button } from "../../components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "../../components/ui/dialog";
import { Input, Label, NativeSelect, Textarea } from "../../components/ui/input";
import { CHANNELS, type AlertTypeRecord, type Channel, type TemplateRecord } from "./model";
import { PLACEHOLDERS, TemplatePreview } from "./TemplatePreview";

export const PURPOSE_LABELS: Record<NonNullable<TemplateRecord["purpose"]>, string> = {
  alert: "Новый алерт",
  silent_resolve: "Закрылся сам (тихое письмо)",
  digest: "Сводка",
};

interface TemplateDialogProps {
  template: TemplateRecord;
  types: AlertTypeRecord[];
  readOnly: boolean;
  onClose: () => void;
  onApply: (template: TemplateRecord) => void;
}

export function TemplateDialog({ template, types, readOnly, onClose, onApply }: TemplateDialogProps) {
  const [draft, setDraft] = useState(template);
  const body = useRef<HTMLTextAreaElement>(null);
  const set = (patch: Partial<TemplateRecord>) => setDraft((current) => ({ ...current, ...patch }));
  const insert = (field: string) => {
    const area = body.current;
    const at = area?.selectionStart ?? draft.body.length;
    set({ body: `${draft.body.slice(0, at)}{${field}}${draft.body.slice(at)}` });
  };
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>Шаблон сообщения</DialogTitle>
        </DialogHeader>
        <div className="grid gap-5 md:grid-cols-[1fr_16rem]">
          <fieldset disabled={readOnly} className="grid gap-4">
            <TemplateTarget draft={draft} types={types} set={set} />
            {draft.channel === "mail" && (
              <Label>
                Тема письма
                <Input value={draft.subject ?? ""} onChange={(event) => set({ subject: event.target.value || null })} />
              </Label>
            )}
            <Label>
              Текст
              <Textarea ref={body} rows={7} value={draft.body} onChange={(event) => set({ body: event.target.value })} />
            </Label>
            <div className="flex flex-wrap gap-1">
              {PLACEHOLDERS.map((field) => (
                <Button key={field.key} type="button" variant="secondary" size="sm" className="h-6 px-2 text-xs" onClick={() => insert(field.key)}>
                  + {field.label}
                </Button>
              ))}
            </div>
          </fieldset>
          <TemplatePreview template={draft} />
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {readOnly ? "Закрыть" : "Отмена"}
          </Button>
          {!readOnly && (
            <Button disabled={draft.body.trim() === ""} onClick={() => onApply(draft)}>
              Применить
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

interface TargetProps {
  draft: TemplateRecord;
  types: AlertTypeRecord[];
  set: (patch: Partial<TemplateRecord>) => void;
}

function TemplateTarget({ draft, types, set }: TargetProps) {
  // Кабинет показывает поля алерта сам, текст шаблона в нём не виден.
  const channels = CHANNELS.filter((channel) => channel.value !== "cabinet" || draft.channel === "cabinet");
  return (
    <div className="grid gap-4 sm:grid-cols-3">
      <Label>
        Для алерта
        <NativeSelect value={draft.alert_type_code ?? ""} onChange={(event) => set({ alert_type_code: event.target.value || null })}>
          <option value="">Все типы</option>
          {types.map((type) => (
            <option key={type.code} value={type.code}>
              {type.title}
            </option>
          ))}
        </NativeSelect>
      </Label>
      <Label>
        Когда
        <NativeSelect
          value={draft.purpose ?? "alert"}
          onChange={(event) => set({ purpose: event.target.value as NonNullable<TemplateRecord["purpose"]> })}
        >
          {Object.entries(PURPOSE_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </NativeSelect>
      </Label>
      <Label>
        Канал
        <NativeSelect value={draft.channel} onChange={(event) => set({ channel: event.target.value as Channel })}>
          {channels.map((channel) => (
            <option key={channel.value} value={channel.value}>
              {channel.label}
            </option>
          ))}
        </NativeSelect>
      </Label>
    </div>
  );
}
