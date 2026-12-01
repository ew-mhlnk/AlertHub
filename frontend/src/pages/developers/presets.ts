// Готовые тестовые события для POST /api/v1/events: разработчик видит рабочий пример и может отправить его сразу.
export interface EventPreset {
  label: string;
  body: () => object;
}

const now = () => new Date().toISOString().replace(/\.\d+Z$/, "Z");
const eventId = () => `test-${crypto.randomUUID()}`;

export const EVENT_PRESETS: EventPreset[] = [
  {
    label: "Трекер ушёл на обслуживание",
    body: () => ({
      event_id: eventId(),
      source: "truckoffice",
      type: "unit.maintenance_started",
      occurred_at: now(),
      subject: { kind: "unit", id: "PFT-0001" },
      payload: { reason: "плановое ТО" },
    }),
  },
  {
    label: "Обслуживание закончено",
    body: () => ({
      event_id: eventId(),
      source: "truckoffice",
      type: "unit.maintenance_finished",
      occurred_at: now(),
      subject: { kind: "unit", id: "PFT-0001" },
      payload: {},
    }),
  },
];
