// Сроки хранения: сколько дней держать журналы и служебные данные, потом их удаляет очистка.
import type { AdminApi } from "../../api/admin";
import { ApiErrorView } from "../../components/ApiErrorView";
import { Loading } from "../../components/ListState";
import { Card } from "../../components/ui/card";
import { Input } from "../../components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../../components/ui/table";
import { SaveBar } from "../settings/SaveBar";
import { useDirectoryDraft } from "../settings/useDirectoryDraft";

interface RetentionPolicy {
  data_kind: string;
  retention_days: number;
}

const KIND_LABELS: Record<string, string> = {
  alert_timeline: "Журнал алертов",
  alert_evidence: "Данные, по которым сработал алерт",
  deliveries: "Отправки уведомлений",
  audit_log: "Журнал аудита",
  directory_revisions: "Старые версии справочников",
  processed_messages: "Отметки обработанных сообщений",
  idempotency_keys: "Ключи повторных запросов",
  scheduled_jobs: "Завершённые фоновые задачи и отправки webhooks",
};

export function RetentionTab({ api, canEdit }: { api: AdminApi; canEdit: boolean }) {
  const draft = useDirectoryDraft<RetentionPolicy>(api, "retention_policies");
  const change = (kind: string, days: number) =>
    draft.setItems((items) => items.map((item) => (item.data_kind === kind ? { ...item, retention_days: days } : item)));
  return (
    <>
      <ApiErrorView error={draft.loadError} />
      {draft.items === null && <Loading />}
      {draft.items !== null && (
        <Card className="overflow-hidden">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Данные</TableHead>
                <TableHead className="w-40">Хранить, дней</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {draft.items.map((item) => (
                <TableRow key={item.data_kind}>
                  <TableCell>{KIND_LABELS[item.data_kind] ?? item.data_kind}</TableCell>
                  <TableCell>
                    <Input
                      type="number"
                      min={1}
                      value={item.retention_days}
                      disabled={!canEdit}
                      aria-label={KIND_LABELS[item.data_kind] ?? item.data_kind}
                      onChange={(event) => change(item.data_kind, Math.max(1, Number(event.target.value)))}
                    />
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
