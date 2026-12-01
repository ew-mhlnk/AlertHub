// Справочники: перечень с ревизиями, содержимое и замена с причиной (FR-11; AGENTS 4, п. 22).
// Редактор — JSON записей: формат каждой записи описан в contracts/directories.schema.json и проверяется API.
// Сохранение отправляет ревизию из ETag (If-Match): если справочник успел поменять кто-то ещё, API ответит 409.
import { useCallback, useEffect, useState } from "react";

import type { AdminApi, Directory, DirectoryHead, DirectoryName } from "../../api/admin";
import type { ApiFailure } from "../../api/http";
import { formatTime } from "../../components/alertLabels";
import { ApiErrorView } from "../../components/ApiErrorView";

const DIRECTORY_LABELS: Record<DirectoryName, string> = {
  alert_types: "Типы алертов",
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
    <main>
      <h1>Справочники</h1>
      <p>Изменения действуют только на новые алерты и задачи. Каждое изменение сохраняется в истории с причиной.</p>
      <ApiErrorView error={error} />
      {heads === null && error === null && <p>Загрузка…</p>}
      <ul>
        {heads?.map((head) => (
          <li key={head.name} data-testid="directory">
            <button onClick={() => setSelected(head.name)} aria-pressed={selected === head.name}>
              {DIRECTORY_LABELS[head.name]}
            </button>{" "}
            ревизия {head.revision}
            {head.changed_at ? `, изменён ${formatTime(head.changed_at)}` : ", не менялся"}
          </li>
        ))}
      </ul>
      {selected !== null && (
        <DirectoryEditor
          key={`${selected}:${version}`}
          api={api}
          name={selected}
          canEdit={canEdit}
          onSaved={() => setVersion((value) => value + 1)}
        />
      )}
    </main>
  );
}

interface EditorProps {
  api: AdminApi;
  name: DirectoryName;
  canEdit: boolean;
  onSaved: () => void;
}

function DirectoryEditor({ api, name, canEdit, onSaved }: EditorProps) {
  const { loaded, text, setText, error, setError } = useDirectory(api, name);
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
    return error === null ? <p>Загрузка…</p> : <ApiErrorView error={error} />;
  }
  return (
    <section aria-label={DIRECTORY_LABELS[name]}>
      <h2>
        {DIRECTORY_LABELS[name]} — ревизия {loaded.directory.revision}, записей {loaded.directory.items.length}
      </h2>
      <textarea
        aria-label="Записи справочника"
        value={text}
        readOnly={!canEdit}
        onChange={(event) => setText(event.target.value)}
        rows={24}
        cols={120}
        spellCheck={false}
      />
      <ApiErrorView error={error} />
      {error?.code === "revision_conflict" && <button onClick={onSaved}>Загрузить свежую версию</button>}
      {canEdit && (
        <p>
          <label>
            Причина изменения <input value={reason} onChange={(event) => setReason(event.target.value)} size={60} />
          </label>{" "}
          <button disabled={saving || reason.trim().length < 3} onClick={() => void save()}>
            {saving ? "Сохранение…" : "Сохранить новую ревизию"}
          </button>
        </p>
      )}
    </section>
  );
}

/** Содержимое справочника, его ETag и текст редактора. */
function useDirectory(api: AdminApi, name: DirectoryName) {
  const [loaded, setLoaded] = useState<{
    directory: Directory;
    etag: string;
  } | null>(null);
  const [text, setText] = useState("");
  const [error, setError] = useState<ApiFailure | null>(null);

  useEffect(() => {
    let cancelled = false;
    void api.getDirectory(name).then((response) => {
      if (cancelled) {
        return;
      }
      if (response.kind === "ok") {
        setLoaded({
          directory: response.data,
          etag: response.etag ?? `"${response.data.revision}"`,
        });
        setText(JSON.stringify(response.data.items, null, 2));
      } else {
        setError(response);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [api, name]);
  return { loaded, text, setText, error, setError };
}

function parseItems(text: string): object[] | null {
  try {
    const value: unknown = JSON.parse(text);
    if (
      Array.isArray(value) &&
      value.every((item) => typeof item === "object" && item !== null && !Array.isArray(item))
    ) {
      return value as object[];
    }
  } catch {
    return null;
  }
  return null;
}
