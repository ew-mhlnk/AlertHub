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
} from "../../components/alertLabels";
import { Button } from "../../components/ui/button";
import { Input, Label, NativeSelect } from "../../components/ui/input";
import { FIELDS, type AlertsView } from "./alertTabs";

const NO_FILTERS = { status: "", type_code: "", tms_trip_id: "", unit_id: "" } as const;

interface AlertFiltersProps {
  view: AlertsView;
  onApply: (view: AlertsView) => void;
}

export function AlertFilters({ view, onApply }: AlertFiltersProps) {
  const [draft, setDraft] = useState(view);
  const { tab } = view;
  const statuses = tab.statuses.length > 0 ? tab.statuses : (Object.keys(ALERT_STATUS_LABELS) as AlertStatus[]);
  const filled = [view, draft].some((item) => FIELDS.some((field) => item[field].trim() !== ""));
  const reset = () => {
    setDraft({ ...view, ...NO_FILTERS });
    onApply({ ...view, ...NO_FILTERS });
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onApply(draft);
  };
  return (
    <form onSubmit={submit} aria-label="Фильтры" className="mb-4 flex flex-wrap items-end gap-3">
      <Label className="w-44">
        Статус
        <NativeSelect
          value={draft.status}
          onChange={(event) => setDraft({ ...draft, status: event.target.value as AlertStatus | "" })}
        >
          <option value="">Любой</option>
          {statuses.map((status) => (
            <option key={status} value={status}>
              {ALERT_STATUS_LABELS[status]}
            </option>
          ))}
        </NativeSelect>
      </Label>
      <Label className="w-64">
        Тип
        <NativeSelect
          value={draft.type_code}
          onChange={(event) => setDraft({ ...draft, type_code: event.target.value })}
        >
          <TypeOptions categories={tab.categories.length > 0 ? tab.categories : CATEGORY_ORDER} />
        </NativeSelect>
      </Label>
      <Label className="w-36">
        Рейс TMS
        <Input
          value={draft.tms_trip_id}
          onChange={(event) => setDraft({ ...draft, tms_trip_id: event.target.value })}
        />
      </Label>
      <Label className="w-36">
        Трекер
        <Input value={draft.unit_id} onChange={(event) => setDraft({ ...draft, unit_id: event.target.value })} />
      </Label>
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
