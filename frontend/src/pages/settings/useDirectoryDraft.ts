// Справочник как черновик для формы: загрузка с ревизией (ETag), правка записей и сохранение с причиной.
// Если справочник успел изменить кто-то ещё, API ответит 409, и форма предложит загрузить свежую версию.
import { useCallback, useEffect, useState } from "react";

import type { AdminApi, DirectoryName } from "../../api/admin";
import type { ApiFailure } from "../../api/http";

export interface DirectoryDraft<Item> {
  items: Item[] | null;
  revision: number | null;
  loadError: ApiFailure | null;
  dirty: boolean;
  setItems: (update: (items: Item[]) => Item[]) => void;
  save: (reason: string) => Promise<ApiFailure | null>;
  reset: () => void;
}

export function useDirectoryDraft<Item extends object>(api: AdminApi, name: DirectoryName): DirectoryDraft<Item> {
  const [loaded, setLoaded] = useState<{ items: Item[]; etag: string; revision: number } | null>(null);
  const [draft, setDraft] = useState<Item[] | null>(null);
  const [loadError, setLoadError] = useState<ApiFailure | null>(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let cancelled = false;
    void api.getDirectory(name).then((response) => {
      if (cancelled) {
        return;
      }
      if (response.kind === "error") {
        setLoadError(response);
        return;
      }
      const items = response.data.items as Item[];
      setLoaded({ items, etag: response.etag ?? `"${response.data.revision}"`, revision: response.data.revision });
      setDraft(items);
      setLoadError(null);
    });
    return () => {
      cancelled = true;
    };
  }, [api, name, version]);

  const save = useCallback(
    async (reason: string) => {
      if (loaded === null || draft === null) {
        return null;
      }
      const response = await api.replaceDirectory(name, loaded.etag, reason, draft);
      if (response.kind === "error") {
        return response;
      }
      setVersion((value) => value + 1);
      return null;
    },
    [api, name, loaded, draft],
  );

  return {
    items: draft,
    revision: loaded?.revision ?? null,
    loadError,
    dirty: loaded !== null && JSON.stringify(loaded.items) !== JSON.stringify(draft),
    setItems: (update) => setDraft((current) => (current === null ? current : update(current))),
    save,
    reset: () => setVersion((value) => value + 1),
  };
}
