// «Рабочие часы»: дни и часы офиса (параметр working_hours, D-20). По ним молчат типы с признаком «Только в рабочие часы».
import { Clock3Icon } from "lucide-react";

import type { AdminApi } from "../../api/admin";
import { ApiErrorView } from "../../components/ApiErrorView";
import { EmptyState, Loading } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { Badge } from "../../components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import type { AlertTypeRecord, DutyShift, ParameterRecord } from "./model";
import { SaveBar } from "./SaveBar";
import { ShiftsEditor, type Schedule } from "./ScheduleEditor";
import { WORKING_HOURS_KEY } from "./schedule";
import { useDirectoryDraft } from "./useDirectoryDraft";

const SATURDAY: DutyShift = { weekdays: [6], from: "08:30", to: "17:00" };

export function WorkingHoursPage({ api, canEdit }: { api: AdminApi; canEdit: boolean }) {
  const parameters = useDirectoryDraft<ParameterRecord>(api, "parameters");
  const types = useDirectoryDraft<AlertTypeRecord>(api, "alert_types");
  const hours = parameters.items?.find((item) => item.key === WORKING_HOURS_KEY)?.value as Schedule | undefined;
  const change = (value: Schedule) =>
    parameters.setItems((items) => items.map((item) => (item.key === WORKING_HOURS_KEY ? { ...item, value } : item)));
  return (
    <>
      <PageHeader
        title="Рабочие часы"
        description="Когда офис работает. Вне этих часов алерты из списка ниже молчат, а время на ответ не идёт. Остальные приходят круглосуточно."
      />
      <ApiErrorView error={parameters.loadError ?? types.loadError} />
      {parameters.items === null && parameters.loadError === null && <Loading />}
      {parameters.items !== null && (
        <div className="grid gap-4">
          <Card>
            <CardHeader>
              <CardTitle>Дни и часы офиса</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-3">
              {hours === undefined && <EmptyState icon={Clock3Icon} title="Рабочие часы не заданы">Все алерты приходят круглосуточно.</EmptyState>}
              {hours !== undefined && (
                <ShiftsEditor value={hours} disabled={!canEdit} addLabel="Другие часы для отдельных дней" newShift={SATURDAY} onChange={change} />
              )}
            </CardContent>
          </Card>
          <OfficeTypes types={types.items ?? []} />
        </div>
      )}
      <SaveBar dirty={parameters.dirty} canEdit={canEdit} onSave={parameters.save} onReset={parameters.reset} />
    </>
  );
}

function OfficeTypes({ types }: { types: AlertTypeRecord[] }) {
  const quiet = types.filter((type) => type.office_hours);
  return (
    <Card>
      <CardHeader>
        <CardTitle>Что молчит вне рабочих часов</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-3">
        <div className="flex flex-wrap gap-2">
          {quiet.map((type) => (
            <Badge key={type.code} variant="outline">
              {type.title}
            </Badge>
          ))}
          {quiet.length === 0 && <span className="text-sm text-muted-foreground">Ничего: все алерты приходят круглосуточно.</span>}
        </div>
        <p className="text-sm text-muted-foreground">Список меняется в разделе «Типы алертов», в настройках нужного типа.</p>
      </CardContent>
    </Card>
  );
}
