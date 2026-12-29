// Вкладки списка алертов. Каждая группа типов лежит ровно в одной вкладке открытых алертов.
import type { AlertCategory, AlertFilter, AlertStatus } from "../../api/alerts";
import { CLOSED_ALERT_STATUSES, HOT_CATEGORIES, OPEN_ALERT_STATUSES } from "../../components/alertLabels";

export interface AlertTab {
  id: string;
  label: string;
  hint: string;
  /** Пусто — все группы. */
  categories: AlertCategory[];
  /** Пусто — все статусы. */
  statuses: AlertStatus[];
}

const HOT: AlertTab = {
  id: "hot",
  label: "Горят сейчас",
  hint: "Открытые алерты по грузу, безопасности рейса, связи и датчикам: на них реагируют круглосуточно.",
  categories: HOT_CATEGORIES,
  statuses: OPEN_ALERT_STATUSES,
};

export const ALERT_TABS: AlertTab[] = [
  HOT,
  {
    id: "documents",
    label: "Документы и офис",
    hint: "Открытые алерты по документам рейса и просьбы заполнить заказ в TMS: можно решать в рабочее время.",
    categories: ["documents", "order"],
    statuses: OPEN_ALERT_STATUSES,
  },
  {
    id: "service",
    label: "Технические",
    hint: "Открытые служебные алерты TECH-*: сбои сервиса, доставка сообщений, привязка трекеров.",
    categories: ["service"],
    statuses: OPEN_ALERT_STATUSES,
  },
  {
    id: "closed",
    label: "Закрытые",
    hint: "Закрытые алерты всех групп, новые сверху.",
    categories: [],
    statuses: CLOSED_ALERT_STATUSES,
  },
  {
    id: "all",
    label: "Все",
    hint: "Открытые и закрытые алерты всех групп, новые сверху.",
    categories: [],
    statuses: [],
  },
];

/** Что выбрано на странице: вкладка и уточняющие поля. Хранится в адресе, чтобы ссылку можно было переслать. */
export interface AlertsView {
  tab: AlertTab;
  status: AlertStatus | "";
  type_code: string;
  tms_trip_id: string;
  unit_id: string;
}

/** Уточняющие поля вкладки. */
export const FIELDS = ["status", "type_code", "tms_trip_id", "unit_id"] as const;

export function viewFromSearch(search: string): AlertsView {
  const params = new URLSearchParams(search);
  const [status, type_code, tms_trip_id, unit_id] = FIELDS.map((field) => params.get(field) ?? "");
  const tab = ALERT_TABS.find((item) => item.id === params.get("tab")) ?? HOT;
  const known = [...OPEN_ALERT_STATUSES, ...CLOSED_ALERT_STATUSES].find((item) => item === status) ?? "";
  return { tab, status: known, type_code: type_code ?? "", tms_trip_id: tms_trip_id ?? "", unit_id: unit_id ?? "" };
}

export function searchFromView(view: AlertsView): string {
  const params = new URLSearchParams();
  if (view.tab !== HOT) {
    params.set("tab", view.tab.id);
  }
  for (const field of FIELDS) {
    if (view[field].trim() !== "") {
      params.set(field, view[field].trim());
    }
  }
  const query = params.toString();
  return query === "" ? "" : `?${query}`;
}

export function filterFromView({ tab, status, type_code, tms_trip_id, unit_id }: AlertsView): AlertFilter {
  return {
    statuses: status === "" ? tab.statuses : [status],
    categories: tab.categories,
    type_code,
    tms_trip_id,
    unit_id,
  };
}
