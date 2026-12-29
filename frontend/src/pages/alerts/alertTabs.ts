// Вкладки списка алертов. Каждая группа типов лежит ровно в одной вкладке открытых алертов.
import type { AlertCategory, AlertFilter, AlertSortField, AlertStatus } from "../../api/alerts";
import {
  CLOSED_ALERT_STATUSES,
  HOT_CATEGORIES,
  OPEN_ALERT_STATUSES,
  SEVERITY_ORDER,
  type Severity,
} from "../../components/alertLabels";
import { sortFromText, sortToText, type Sort } from "../../components/sorting";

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
    hint: "Закрытые алерты всех групп.",
    categories: [],
    statuses: CLOSED_ALERT_STATUSES,
  },
  {
    id: "all",
    label: "Все",
    hint: "Открытые и закрытые алерты всех групп.",
    categories: [],
    statuses: [],
  },
];

/** Что выбрано на странице: вкладка и уточняющие поля. Хранится в адресе, чтобы ссылку можно было переслать. */
export interface AlertsView {
  tab: AlertTab;
  status: AlertStatus | "";
  severity: Severity | "";
  type_code: string;
  tms_trip_id: string;
  tms_order_id: string;
  unit_id: string;
  /** Дни периода включительно, ГГГГ-ММ-ДД по местному времени браузера. */
  from: string;
  to: string;
  sort: Sort<AlertSortField> | null;
}

/** Уточняющие поля вкладки. */
export const FIELDS = [
  "status",
  "severity",
  "type_code",
  "tms_trip_id",
  "tms_order_id",
  "unit_id",
  "from",
  "to",
] as const;

const SORT_FIELDS: AlertSortField[] = [
  "triggered_at",
  "title",
  "severity",
  "status",
  "tms_trip_id",
  "tms_order_id",
  "unit_id",
];

export function viewFromSearch(search: string): AlertsView {
  const params = new URLSearchParams(search);
  const value = (name: string) => params.get(name) ?? "";
  return {
    tab: ALERT_TABS.find((item) => item.id === params.get("tab")) ?? HOT,
    status: [...OPEN_ALERT_STATUSES, ...CLOSED_ALERT_STATUSES].find((item) => item === params.get("status")) ?? "",
    severity: SEVERITY_ORDER.find((item) => item === params.get("severity")) ?? "",
    type_code: value("type_code"),
    tms_trip_id: value("tms_trip_id"),
    tms_order_id: value("tms_order_id"),
    unit_id: value("unit_id"),
    from: dayStart(value("from")) === "" ? "" : value("from"),
    to: dayStart(value("to")) === "" ? "" : value("to"),
    sort: sortFromText(value("sort"), SORT_FIELDS),
  };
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
  if (view.sort !== null) {
    params.set("sort", sortToText(view.sort));
  }
  const query = params.toString();
  return query === "" ? "" : `?${query}`;
}

export function filterFromView({ tab, status, from, to, ...fields }: AlertsView): AlertFilter {
  return {
    ...fields,
    statuses: status === "" ? tab.statuses : [status],
    categories: tab.categories,
    triggered_from: dayStart(from),
    triggered_to: dayStart(to, 1),
  };
}

/** Начало местного дня в UTC; shift — сдвиг в днях. Не дата — пустая строка. */
function dayStart(day: string, shift = 0): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day);
  if (match === null) {
    return "";
  }
  const start = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]) + shift);
  return start.toISOString();
}
