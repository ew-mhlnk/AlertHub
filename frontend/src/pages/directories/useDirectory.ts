// Загрузка справочника с его ETag и текстом для редактора JSON.
import { useEffect, useState } from "react";

import type { AdminApi, Directory, DirectoryName } from "../../api/admin";
import type { ApiFailure } from "../../api/http";
import { useUnsavedChanges } from "../../components/LeaveGuard";

/** Содержимое справочника, его ETag и текст редактора. */
export function useDirectory(api: AdminApi, name: DirectoryName, canEdit: boolean) {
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
        setText(textOf(response.data));
      } else {
        setError(response);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [api, name]);
  useUnsavedChanges(canEdit && loaded !== null && text !== textOf(loaded.directory));
  return { loaded, text, setText, error, setError };
}

function textOf(directory: Directory): string {
  return JSON.stringify(directory.items, null, 2);
}

export function parseItems(text: string): object[] | null {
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
