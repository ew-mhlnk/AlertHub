// Окно «Выдать ключ»: название системы, права галочками и, если нужно, от имени какой системы она отвечает.
import { PlusIcon } from "lucide-react";
import { useState, type FormEvent } from "react";

import type { AdminApi, ApiClientCreated, ApiClientScope } from "../../api/admin";
import type { ApiFailure } from "../../api/http";
import { ApiErrorView } from "../../components/ApiErrorView";
import { CheckboxList } from "../../components/CheckboxList";
import { Button } from "../../components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "../../components/ui/dialog";
import { FieldHint, Input, Label, NativeSelect } from "../../components/ui/input";
import { IDENTITY_SYSTEMS, SCOPES } from "./scopes";

interface NewClientDialogProps {
  api: AdminApi;
  onIssued: (client: ApiClientCreated) => void;
}

export function NewClientDialog({ api, onIssued }: NewClientDialogProps) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [scopes, setScopes] = useState<ApiClientScope[]>([]);
  const [system, setSystem] = useState("");
  const [error, setError] = useState<ApiFailure | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const identity = system === "" ? null : (system as (typeof IDENTITY_SYSTEMS)[number]["value"]);
    const response = await api.createApiClient({ name, scopes, identity_system: identity });
    if (response.kind === "error") {
      setError(response);
      return;
    }
    setError(null);
    setName("");
    setScopes([]);
    setOpen(false);
    onIssued(response.data);
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button>
          <PlusIcon /> Выдать ключ
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-2xl">
        <form onSubmit={(event) => void submit(event)} aria-label="Новый клиент API" className="grid gap-4">
          <DialogHeader>
            <DialogTitle>Новый клиент API</DialogTitle>
            <DialogDescription>Ключ покажем один раз сразу после создания.</DialogDescription>
          </DialogHeader>
          <ClientFields name={name} setName={setName} system={system} setSystem={setSystem} />
          <fieldset className="grid gap-2">
            <legend className="mb-2 text-sm font-medium">Права</legend>
            <CheckboxList options={SCOPES} selected={scopes} onChange={setScopes} showCode columns={2} />
          </fieldset>
          <ApiErrorView error={error} />
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setOpen(false)}>
              Отмена
            </Button>
            <Button type="submit" disabled={name.trim().length < 2 || scopes.length === 0}>
              Выдать ключ
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

interface FieldsProps {
  name: string;
  setName: (value: string) => void;
  system: string;
  setSystem: (value: string) => void;
}

function ClientFields({ name, setName, system, setSystem }: FieldsProps) {
  return (
    <>
    <Label>
      Название
      <Input value={name} onChange={(event) => setName(event.target.value)} placeholder="Например, TMS" />
    </Label>
    <Label>
      От имени системы
      <NativeSelect value={system} onChange={(event) => setSystem(event.target.value)}>
        <option value="">Нет (без реакций от имени сотрудников)</option>
        {IDENTITY_SYSTEMS.map((item) => (
          <option key={item.value} value={item.value}>
            {item.label}
          </option>
        ))}
      </NativeSelect>
      <FieldHint>Нужно, если система будет присылать реакции сотрудников по их ID в этой системе.</FieldHint>
    </Label>
    </>
  );
}
