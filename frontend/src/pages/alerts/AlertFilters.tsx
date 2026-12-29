// Уточняющие поля списка алертов: статус и тип — только те, что бывают на выбранной вкладке.
import { SearchIcon, XIcon } from "lucide-react";
import { useState, type FormEvent } from "react";

import type { AlertCategory, AlertStatus } from "../../api/alerts";
import {
  ALERT_STATUS_LABELS,
  ALERT_TYPE_TITLES,
  CATEGORY_LABELS,
  CATEGORY_ORDER,
  defaultCategory,
  SEVERITY_LABELS,
  SEVERITY_ORDER,
  type Severity,
} from "../../components/alertLabels";
import { Button } from "../../components/ui/button";
import { Input, Label, NativeSelect } from "../../components/ui/input";
import { FIELDS, type AlertTab, type AlertsView } from "./alertTabs";

const NO_FILTERS = {
  status: "",
  severity: "",
  type_code: "",
  tms_trip_id: "",
  tms_order_id: "",
  unit_id: "",
  from: "",
  to: "",
} as const;

const TEXT_FIELDS = [
  { field: "tms_trip_id", label: "Рейс TMS", type: "text" },
  { field: "tms_order_id", label: "Заказ", type: "text" },
  { field: "unit_id", label: "Трекер", type: "text" },
  { field: "from", label: "Сработал с", type: "date" },
  { field: "to", label: "Сработал по", type: "date" },
] as const;

interface AlertFiltersProps {
  view: AlertsView;
  onApply: (view: AlertsView) => void;
}

export function AlertFilters({ view, onApply }: AlertFiltersProps) {
  const [draft, setDraft] = useState(view);
  const { tab } = view;
  const filled = [view, draft].some((item) => FIELDS.some((field) => item[field].trim() !== ""));
  const reset = () => {
    setDraft({ ...view, ...NO_FILTERS });
    onApply({ ...view, ...NO_FILTERS });
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    // Порядок меняют в таблице, пока фильтры ещё не применены.
    onApply({ ...draft, sort: view.sort });
  };
  return (
    <form onSubmit={submit} aria-label="Фильтры" className="mb-4 flex flex-wrap items-end gap-3">
      <StatusSelect tab={tab} value={draft.status} onChange={(status) => setDraft({ ...draft, status })} />
      <SeveritySelect value={draft.severity} onChange={(severity) => setDraft({ ...draft, severity })} />
      <Label className="w-64">
        Тип
        <NativeSelect
          value={draft.type_code}
          onChange={(event) => setDraft({ ...draft, type_code: event.target.value })}
        >
          <TypeOptions categories={tab.categories.length > 0 ? tab.categories : CATEGORY_ORDER} />
        </NativeSelect>
      </Label>
      {TEXT_FIELDS.map(({ field, label, type }) => (
        <Label key={field} className="w-36">
          {label}
          <Input
            type={type}
            value={draft[field]}
            onChange={(event) => setDraft({ ...draft, [field]: event.target.value })}
          />
        </Label>
      ))}
      <Button type="submit">
        <SearchIcon /> Найти
      </Button>
      {filled && (
        <Button type="button" variant="ghost" onClick={reset}>
          <XIcon /> Сбросить
        </Button>
      )}
    </form>
  );
}

/** Типы по группам: тип из другой вкладки здесь ничего бы не нашёл. */
function TypeOptions({ categories }: { categories: AlertCategory[] }) {
  return (
    <>
      <option value="">Все типы</option>
      {categories.map((category) => (
        <optgroup key={category} label={CATEGORY_LABELS[category]}>
          {Object.entries(ALERT_TYPE_TITLES)
            .filter(([code]) => defaultCategory(code) === category)
            .map(([code, title]) => (
              <option key={code} value={code}>
                {title}
              </option>
            ))}
        </optgroup>
      ))}
    </>
  );
}

interface SelectProps<Value extends string> {
  value: Value | "";
  onChange: (value: Value | "") => void;
}

/** Только статусы, которые бывают на вкладке. */
function StatusSelect({ tab, value, onChange }: SelectProps<AlertStatus> & { tab: AlertTab }) {
  const statuses = tab.statuses.length > 0 ? tab.statuses : (Object.keys(ALERT_STATUS_LABELS) as AlertStatus[]);
  return (
    <Label className="w-44">
      Статус
      <NativeSelect value={value} onChange={(event) => onChange(event.target.value as AlertStatus | "")}>
        <option value="">Любой</option>
        {statuses.map((status) => (
          <option key={status} value={status}>
            {ALERT_STATUS_LABELS[status]}
          </option>
        ))}
      </NativeSelect>
    </Label>
  );
}

function SeveritySelect({ value, onChange }: SelectProps<Severity>) {
  return (
    <Label className="w-36">
      Важность
      <NativeSelect value={value} onChange={(event) => onChange(event.target.value as Severity | "")}>
        <option value="">Любая</option>
        {SEVERITY_ORDER.map((severity) => (
          <option key={severity} value={severity}>
            {SEVERITY_LABELS[severity]}
          </option>
        ))}
      </NativeSelect>
    </Label>
  );
}
