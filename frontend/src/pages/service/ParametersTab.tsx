// Параметры сервиса: ключи читает код, поэтому меняется только значение. Число, да/нет или текст, иначе JSON.
import { useState } from "react";

import type { AdminApi } from "../../api/admin";
import { ApiErrorView } from "../../components/ApiErrorView";
import { Loading } from "../../components/ListState";
import { Card } from "../../components/ui/card";
import { Input } from "../../components/ui/input";
import { Switch } from "../../components/ui/switch";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../../components/ui/table";
import type { ParameterRecord } from "../settings/model";
import { SaveBar } from "../settings/SaveBar";
import { UNCHECKED_TYPES_KEY } from "../settings/documentTypes";
import { WORKING_HOURS_KEY } from "../settings/schedule";
import { useDirectoryDraft } from "../settings/useDirectoryDraft";

export function ParametersTab({ api, canEdit }: { api: AdminApi; canEdit: boolean }) {
  const draft = useDirectoryDraft<ParameterRecord>(api, "parameters");
  const change = (key: string, value: unknown) =>
    draft.setItems((items) => items.map((item) => (item.key === key ? { ...item, value } : item)));
  return (
    <>
      <ApiErrorView error={draft.loadError} />
      {draft.items === null && <Loading />}
      {draft.items !== null && (
        <Card className="overflow-hidden">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Параметр</TableHead>
                <TableHead className="w-72">Значение</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {draft.items.filter((item) => !OWN_PAGE.includes(item.key)).map((item) => (
                <TableRow key={item.key} data-testid="parameter-row">
                  <TableCell className="whitespace-normal">
                    <div>{item.description}</div>
                    <code className="text-xs text-muted-foreground">{item.key}</code>
                  </TableCell>
                  <TableCell>
                    <ValueField value={item.value} disabled={!canEdit} onChange={(value) => change(item.key, value)} />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Card>
      )}
      <SaveBar dirty={draft.dirty} canEdit={canEdit} onSave={draft.save} onReset={draft.reset} />
    </>
  );
}

/** У этих параметров свои страницы: «Рабочие часы» и «Документы». */
const OWN_PAGE = [WORKING_HOURS_KEY, UNCHECKED_TYPES_KEY];

interface ValueFieldProps {
  value: unknown;
  disabled: boolean;
  onChange: (value: unknown) => void;
}

function ValueField({ value, disabled, onChange }: ValueFieldProps) {
  if (typeof value === "boolean") {
    return <Switch checked={value} disabled={disabled} onCheckedChange={onChange} aria-label="Включено" />;
  }
  if (typeof value === "number") {
    return (
      <Input type="number" value={value} disabled={disabled} onChange={(event) => onChange(Number(event.target.value))} />
    );
  }
  if (typeof value === "string") {
    return <Input value={value} disabled={disabled} onChange={(event) => onChange(event.target.value)} />;
  }
  return <JsonField value={value} disabled={disabled} onChange={onChange} />;
}

function JsonField({ value, disabled, onChange }: ValueFieldProps) {
  const [text, setText] = useState(() => JSON.stringify(value));
  const [invalid, setInvalid] = useState(false);
  return (
    <Input
      className="font-mono text-xs"
      value={text}
      disabled={disabled}
      aria-invalid={invalid}
      onChange={(event) => {
        setText(event.target.value);
        try {
          onChange(JSON.parse(event.target.value));
          setInvalid(false);
        } catch {
          setInvalid(true);
        }
      }}
    />
  );
}
