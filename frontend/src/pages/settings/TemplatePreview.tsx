// Предпросмотр шаблона на примере алерта и список подстановок (поля из белого списка сервиса).
import { Card } from "../../components/ui/card";
import type { TemplateRecord } from "./model";

export const PLACEHOLDERS: { key: string; label: string; sample: string }[] = [
  { key: "alert_title", label: "Название", sample: "Температура в камере вне диапазона" },
  { key: "severity", label: "Важность", sample: "средняя" },
  { key: "tms_trip_id", label: "Рейс", sample: "T-10447" },
  { key: "tms_order_id", label: "Номер заказа TMS", sample: "660001" },
  { key: "unit_id", label: "Трекер", sample: "U-118" },
  { key: "compartment", label: "Камера", sample: "1" },
  { key: "sensor", label: "Датчик", sample: "temp-1" },
  { key: "triggered_at", label: "Время", sample: "01.12.2026 16:54" },
  { key: "reaction_url", label: "Ссылка для ответа", sample: "https://alerthub/r/…" },
  { key: "late_note", label: "Пометка об опоздании", sample: "" },
  { key: "alert_type", label: "Код типа", sample: "FR-1" },
  { key: "alert_count", label: "Число алертов (сводка)", sample: "3" },
  { key: "alert_lines", label: "Список алертов (сводка)", sample: "• FR-1 T-10447\n• FR-2 T-10415" },
];

const SAMPLE = new Map(PLACEHOLDERS.map((field) => [field.key, field.sample]));

/** То же правило, что у сервиса: известное поле подставляется, неизвестное подсвечивается. */
function render(text: string): string {
  return text.replace(/\{([a-z_]+)\}/g, (match, key: string) => SAMPLE.get(key) ?? `⚠ неизвестное поле ${match}`);
}

export function TemplatePreview({ template }: { template: TemplateRecord }) {
  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm font-medium">Как это увидит получатель</p>
      <Card className="bg-muted/40 p-3 text-sm">
        {template.channel === "mail" && template.subject && <p className="mb-2 font-semibold">{render(template.subject)}</p>}
        <p className="whitespace-pre-wrap">{render(template.body) || "…"}</p>
      </Card>
      <p className="text-xs text-muted-foreground">Пример на выдуманном алерте.</p>
    </div>
  );
}
