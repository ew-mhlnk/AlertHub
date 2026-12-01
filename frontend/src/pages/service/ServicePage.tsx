// «Настройки сервиса»: параметры, сроки хранения и сопоставление трекеров с прицепами без правки JSON.
import type { AdminApi } from "../../api/admin";
import { PageHeader } from "../../components/PageHeader";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../../components/ui/tabs";
import { ParametersTab } from "./ParametersTab";
import { RetentionTab } from "./RetentionTab";
import { UnitMappingsTab } from "./UnitMappingsTab";

export function ServicePage({ api, canEdit }: { api: AdminApi; canEdit: boolean }) {
  return (
    <>
      <PageHeader title="Настройки сервиса" description="Общие параметры работы. Каждое сохранение попадает в журнал аудита." />
      <Tabs defaultValue="parameters">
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
