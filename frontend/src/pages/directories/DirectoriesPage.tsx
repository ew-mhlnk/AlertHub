// Справочники: перечень с ревизиями, содержимое и замена с причиной (FR-11; AGENTS 4, п. 22).
// Редактор — JSON записей: формат каждой записи описан в contracts/directories.schema.json и проверяется API.
// Сохранение отправляет ревизию из ETag (If-Match): если справочник успел поменять кто-то ещё, API ответит 409.
import { BookOpenIcon } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import type { AdminApi, DirectoryHead, DirectoryName } from "../../api/admin";
import type { ApiFailure } from "../../api/http";

import { formatTime } from "../../components/alertLabels";
import { ApiErrorView } from "../../components/ApiErrorView";
import { useLeave } from "../../components/LeaveGuard";
import { EmptyState, Loading } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { Button } from "../../components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "../../components/ui/card";
import { Input, Textarea } from "../../components/ui/input";
import { parseItems, useDirectory } from "./useDirectory";

const DIRECTORY_LABELS: Record<DirectoryName, string> = {
  alert_types: "Типы алертов",
  recipient_roles: "Роли и должности",
  recipient_rules: "Кому и куда слать (уровни, SLA, каналы)",
  notification_templates: "Шаблоны уведомлений",
  liveness_thresholds: "Пороги молчания трекеров и датчиков",
  role_assignments: "Дежурные по ролям",
  unit_mappings: "Трекеры и прицепы",
  parameters: "Параметры сервиса",
  retention_policies: "Сроки хранения",
};

interface DirectoriesPageProps {
  api: AdminApi;
  /** Менять справочники может только администратор; аудитор только смотрит. */
  canEdit: boolean;
}

export function DirectoriesPage({ api, canEdit }: DirectoriesPageProps) {
  const [heads, setHeads] = useState<DirectoryHead[] | null>(null);
  const [error, setError] = useState<ApiFailure | null>(null);
  const [selected, setSelected] = useState<DirectoryName | null>(null);
  const [version, setVersion] = useState(0);
  const leave = useLeave();

  useEffect(() => {
    let cancelled = false;
    void api.listDirectories().then((response) => {
      if (cancelled) {
        return;
      }
      if (response.kind === "ok") {
        setHeads(response.data.items);
      } else {
        setError(response);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [api, version]);

  return (
    <>
      <PageHeader
        title="Справочники (JSON)"
        description="Все настройки сервиса в исходном виде. Изменения действуют только на новые алерты, каждое сохраняется в истории с причиной."
      />
      <ApiErrorView error={error} />
      {heads === null && error === null && <Loading />}
      <div className="grid gap-4 lg:grid-cols-[18rem_minmax(0,1fr)]">
        {heads !== null && <DirectoryList heads={heads} selected={selected} onSelect={(name) => name !== selected && leave(() => setSelected(name))} />}
        {selected === null && heads !== null && (
          <Card className="flex">
            <EmptyState icon={BookOpenIcon} title="Выберите справочник слева" />
          </Card>
        )}
        {selected !== null && (
          <DirectoryEditor
            key={`${selected}:${version}`}
            api={api}
            name={selected}
            canEdit={canEdit}
            onSaved={() => setVersion((value) => value + 1)}
          />
        )}
      </div>
    </>
  );
}

interface ListProps {
  heads: DirectoryHead[];
  selected: DirectoryName | null;
  onSelect: (name: DirectoryName) => void;
}

function DirectoryList({ heads, selected, onSelect }: ListProps) {
  return (
    <Card className="self-start">
      <CardHeader>
        <CardTitle>Справочники</CardTitle>
      </CardHeader>
      <nav aria-label="Справочники" className="flex flex-col gap-0.5 p-2">
        {heads.map((head) => (
          <button
            key={head.name}
            data-testid="directory"
            onClick={() => onSelect(head.name)}
            aria-pressed={selected === head.name}
            className="rounded-md px-2 py-1.5 text-left hover:bg-muted aria-pressed:bg-accent aria-pressed:font-medium"
          >
            {DIRECTORY_LABELS[head.name]}
            <span className="block text-xs font-normal text-muted-foreground">
              ревизия {head.revision}
              {head.changed_at ? `, изменён ${formatTime(head.changed_at)}` : ", не менялся"}
            </span>
          </button>
        ))}
      </nav>
    </Card>
  );
}

interface EditorProps {
  api: AdminApi;
  name: DirectoryName;
  canEdit: boolean;
  onSaved: () => void;
}

function DirectoryEditor({ api, name, canEdit, onSaved }: EditorProps) {
  const { loaded, text, setText, error, setError } = useDirectory(api, name, canEdit);
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);

  const save = useCallback(async () => {
    if (loaded === null) {
      return;
    }
    const items = parseItems(text);
    if (items === null) {
      setError({
        kind: "error",
        status: 0,
        message: "Записи — это JSON-массив объектов: проверьте скобки и запятые",
      });
      return;
    }
    setSaving(true);
    const response = await api.replaceDirectory(name, loaded.etag, reason, items);
    setSaving(false);
    if (response.kind === "ok") {
      onSaved();
    } else {
      setError(response);
    }
  }, [api, name, loaded, text, reason, onSaved, setError]);

  if (loaded === null) {
    return error === null ? <Loading /> : <ApiErrorView error={error} />;
  }
  return (
    <Card aria-label={DIRECTORY_LABELS[name]} role="region">
      <CardHeader>
        <CardTitle>{DIRECTORY_LABELS[name]}</CardTitle>
        <CardDescription>
          Ревизия {loaded.directory.revision}, записей {loaded.directory.items.length}
        </CardDescription>
      </CardHeader>
      <CardContent>
        <Textarea
          aria-label="Записи справочника"
          value={text}
          readOnly={!canEdit}
          onChange={(event) => setText(event.target.value)}
          rows={24}
          spellCheck={false}
          className="font-mono text-xs"
        />
        <ApiErrorView error={error} />
        {error?.code === "revision_conflict" && (
          <Button variant="outline" onClick={onSaved}>
            Загрузить свежую версию
          </Button>
        )}
      </CardContent>
      {canEdit && (
        <SaveBar reason={reason} setReason={setReason} disabled={saving || reason.trim().length < 3} saving={saving} onSave={save} />
      )}
    </Card>
  );
}

interface SaveBarProps {
  reason: string;
  setReason: (value: string) => void;
  disabled: boolean;
  saving: boolean;
  onSave: () => Promise<void>;
}

function SaveBar({ reason, setReason, disabled, saving, onSave }: SaveBarProps) {
  return (
    <CardFooter className="flex-wrap">
      <Input
        aria-label="Причина изменения"
        placeholder="Причина изменения"
        value={reason}
        onChange={(event) => setReason(event.target.value)}
        className="max-w-md flex-1"
      />
      <Button disabled={disabled} onClick={() => void onSave()}>
        {saving ? "Сохранение…" : "Сохранить новую ревизию"}
      </Button>
    </CardFooter>
  );
}
