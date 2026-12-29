// «Документы»: какие типы документов водителя, тягача и прицепа проверять (параметр documents_unchecked_types, D-23).
import { FileCheck2Icon } from "lucide-react";
import { useEffect, useState } from "react";

import type { AdminApi, DocumentType } from "../../api/admin";
import type { ApiFailure } from "../../api/http";
import { ApiErrorView } from "../../components/ApiErrorView";
import { EmptyState, Loading } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { useUrlState } from "../../components/useUrlState";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { Input } from "../../components/ui/input";
import { Switch } from "../../components/ui/switch";
import { DOCUMENT_OWNERS, typesOf, UNCHECKED_TYPES_KEY, withChecked } from "./documentTypes";
import type { DocumentOwner, UncheckedTypes } from "./documentTypes";
import type { ParameterRecord } from "./model";
import { SaveBar } from "./SaveBar";
import { useDirectoryDraft } from "./useDirectoryDraft";

const OWNERS = Object.keys(DOCUMENT_OWNERS) as DocumentOwner[];

export function DocumentsPage({ api, canEdit }: { api: AdminApi; canEdit: boolean }) {
  const parameters = useDirectoryDraft<ParameterRecord>(api, "parameters");
  const { types, error } = useDocumentTypes(api);
  const [search, setSearch] = useUrlState("q");
  const parameter = parameters.items?.find((item) => item.key === UNCHECKED_TYPES_KEY);
  const unchecked = (parameter?.value ?? {}) as UncheckedTypes;
  const change = (value: UncheckedTypes) =>
    parameters.setItems((items) => items.map((item) => (item.key === UNCHECKED_TYPES_KEY ? { ...item, value } : item)));
  const isReady = parameters.items !== null && (types !== null || error !== null);
  return (
    <>
      <PageHeader
        title="Документы"
        description="Какие документы проверять перед рейсом и в пути. О выключенных Alert Hub не напоминает. Список типов приходит из TMS, новый тип сначала включён."
      />
      <ApiErrorView error={parameters.loadError ?? error} />
      {!isReady && parameters.loadError === null && <Loading />}
      {isReady && (
        <div className="grid gap-4">
          <Input type="search" aria-label="Найти документ" placeholder="Найти документ" className="max-w-80 bg-card" value={search}
            onChange={(event) => setSearch(event.target.value)} />
          <div className="grid gap-4 lg:grid-cols-3">
            {OWNERS.map((owner) => (
              <OwnerCard
                key={owner}
                title={DOCUMENT_OWNERS[owner]}
                names={typesOf(owner, types ?? [], unchecked)}
                search={search}
                unchecked={unchecked[owner] ?? []}
                disabled={!canEdit || parameter === undefined}
                onChange={(name, checked) => change(withChecked(unchecked, owner, name, checked))}
              />
            ))}
          </div>
        </div>
      )}
      <SaveBar dirty={parameters.dirty} canEdit={canEdit} onSave={parameters.save} onReset={parameters.reset} />
    </>
  );
}

function useDocumentTypes(api: AdminApi): { types: DocumentType[] | null; error: ApiFailure | null } {
  const [types, setTypes] = useState<DocumentType[] | null>(null);
  const [error, setError] = useState<ApiFailure | null>(null);
  useEffect(() => {
    let cancelled = false;
    void api.listDocumentTypes().then((response) => {
      if (cancelled) {
        return;
      }
      if (response.kind === "error") {
        setError(response);
      } else {
        setTypes(response.data.items);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [api]);
  return { types, error };
}

interface OwnerCardProps {
  title: string;
  names: string[];
  search: string;
  unchecked: string[];
  disabled: boolean;
  onChange: (name: string, checked: boolean) => void;
}

function OwnerCard({ title, names, search, unchecked, disabled, onChange }: OwnerCardProps) {
  const found = names.filter((name) => name.toLowerCase().includes(search.trim().toLowerCase()));
  const checkedCount = names.length - unchecked.length;
  return (
    <Card>
      <CardHeader className="flex-row items-center justify-between">
        <CardTitle>{title}</CardTitle>
        <span className="text-xs text-muted-foreground">
          проверяется {checkedCount} из {names.length}
        </span>
      </CardHeader>
      <CardContent>
        {found.length === 0 && <EmptyState icon={FileCheck2Icon} title={names.length === 0 ? "Документов нет" : "Ничего не найдено"} />}
        <ul className="grid gap-1">
          {found.map((name) => (
            <li key={name}>
              <label className="flex min-h-9 items-center gap-3 text-sm">
                <Switch checked={!unchecked.includes(name)} disabled={disabled} onCheckedChange={(checked) => onChange(name, checked)} />
                <span className="min-w-0 break-words">{name}</span>
              </label>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
