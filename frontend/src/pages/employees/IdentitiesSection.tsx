// ID сотрудника в других системах: по ним Alert Hub узнаёт его в TMS, TruckOffice и мессенджерах.
import { PlusIcon, XIcon } from "lucide-react";
import { useState } from "react";

import type { ApiResponse } from "../../api/http";
import type { Employee, IdentitySystem } from "../../api/console";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Choice } from "../../components/ui/choice";
import { Input } from "../../components/ui/input";
import { toast } from "../../components/ui/sonner";
import type { SectionProps } from "./ChannelsSection";
import { SYSTEM_LABELS } from "./EmployeeDialog";

export function IdentitiesSection({ api, employee, canEdit, onChanged }: SectionProps) {
  const [system, setSystem] = useState<IdentitySystem>("telegram");
  const [externalId, setExternalId] = useState("");
  const apply = async (request: Promise<ApiResponse<Employee>>, done: string) => {
    const response = await request;
    if (response.kind === "error") {
      toast.error(response.message);
      return;
    }
    toast.success(done);
    setExternalId("");
    onChanged(response.data);
  };
  return (
    <section className="grid gap-3">
      <h3 className="text-sm font-semibold">ID в других системах</h3>
      {employee.identities.length === 0 && <p className="text-sm text-muted-foreground">Привязок нет</p>}
      <ul className="grid gap-1.5">
        {employee.identities.map((identity) => (
          <li key={`${identity.system}:${identity.external_id}`} className="flex items-center gap-2 text-sm">
            <Badge variant="outline" className="w-28 justify-center">
              {SYSTEM_LABELS[identity.system]}
            </Badge>
            <code className="flex-1 truncate text-xs">{identity.external_id}</code>
            {canEdit && (
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label={`Отвязать ${SYSTEM_LABELS[identity.system]} ${identity.external_id}`}
                onClick={() =>
                  void apply(api.unlinkIdentity(employee.id, identity.system, identity.external_id), "Привязка удалена")
                }
              >
                <XIcon />
              </Button>
            )}
          </li>
        ))}
      </ul>
      {canEdit && (
        <div className="flex gap-2">
          <Choice value={system} labels={SYSTEM_LABELS} onChange={setSystem} className="w-40 shrink-0" aria-label="Система" />
          <Input
            placeholder="ID в этой системе"
            value={externalId}
            onChange={(event) => setExternalId(event.target.value)}
          />
          <Button
            variant="outline"
            disabled={externalId.trim() === ""}
            onClick={() => void apply(api.linkIdentity(employee.id, system, externalId.trim()), "Привязка добавлена")}
          >
            <PlusIcon /> Добавить
          </Button>
        </div>
      )}
    </section>
  );
}
