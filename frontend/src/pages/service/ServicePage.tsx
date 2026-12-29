// «Настройки сервиса»: параметры, сроки хранения и сопоставление трекеров с прицепами без правки JSON.
import { useState } from "react";

import type { AdminApi } from "../../api/admin";
import { useLeave } from "../../components/LeaveGuard";
import { PageHeader } from "../../components/PageHeader";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../../components/ui/tabs";
import { ParametersTab } from "./ParametersTab";
import { RetentionTab } from "./RetentionTab";
import { UnitMappingsTab } from "./UnitMappingsTab";

export function ServicePage({ api, canEdit }: { api: AdminApi; canEdit: boolean }) {
  const [tab, setTab] = useState("parameters");
  const leave = useLeave();
  return (
    <>
      <PageHeader title="Настройки сервиса" description="Общие параметры работы. Каждое сохранение попадает в журнал аудита." />
      {/* Вкладка со своими правками закрывается при переключении, поэтому сначала спрашиваем. Режим manual: иначе
          фокус, вернувшийся на вкладку после «Остаться», открыл бы вопрос снова. */}
      <Tabs value={tab} onValueChange={(next) => leave(() => setTab(next))} activationMode="manual">
        <TabsList>
          <TabsTrigger value="parameters">Параметры</TabsTrigger>
          <TabsTrigger value="units">Трекеры и прицепы</TabsTrigger>
          <TabsTrigger value="retention">Сроки хранения</TabsTrigger>
        </TabsList>
        <TabsContent value="parameters">
          <ParametersTab api={api} canEdit={canEdit} />
        </TabsContent>
        <TabsContent value="units">
          <UnitMappingsTab api={api} canEdit={canEdit} />
        </TabsContent>
        <TabsContent value="retention">
          <RetentionTab api={api} canEdit={canEdit} />
        </TabsContent>
      </Tabs>
    </>
  );
}
