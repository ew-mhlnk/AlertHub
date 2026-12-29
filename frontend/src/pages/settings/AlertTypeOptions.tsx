// Поля типа алерта про закрытие, опоздавшие данные и параметры правила.
import { Input, Label, NativeSelect } from "../../components/ui/input";
import { Switch } from "../../components/ui/switch";
import { toMinutes, toSeconds, type AlertTypeRecord } from "./model";

const RULE_SETTING_LABELS: Record<string, string> = {
  hysteresis: "Гистерезис, °C (запас при возврате в норму)",
  setpoint_tolerance: "Допуск setpoint, °C",
};

const LATE_POLICIES = [
  { value: "escalate_normally", label: "Как обычно, с эскалацией" },
  { value: "notify_without_escalation", label: "Сообщить без эскалации" },
  { value: "auto_resolve_with_report", label: "Только записать и закрыть" },
] as const;

interface OptionsProps {
  draft: AlertTypeRecord;
  set: (patch: Partial<AlertTypeRecord>) => void;
}

export function AlertTypeOptions({ draft, set }: OptionsProps) {
  const settings = draft.rule_settings ?? {};
  return (
    <>
      <Label>
        Когда алерт закрыт
        <NativeSelect
          value={draft.closing_policy}
          onChange={(event) => set({ closing_policy: event.target.value as AlertTypeRecord["closing_policy"] })}
        >
          <option value="all_required">Ответили все обязательные</option>
          <option value="any">Хватит одного ответа</option>
        </NativeSelect>
      </Label>
      <Label>
        Если данные пришли с опозданием
        <NativeSelect
          value={draft.late_policy ?? "escalate_normally"}
          onChange={(event) => set({ late_policy: event.target.value as NonNullable<AlertTypeRecord["late_policy"]> })}
        >
          {LATE_POLICIES.map((policy) => (
            <option key={policy.value} value={policy.value}>
              {policy.label}
            </option>
          ))}
        </NativeSelect>
      </Label>
      <Toggle label="Закрывать сам, когда всё в норме" checked={draft.auto_resolvable} onChange={(auto_resolvable) => set({ auto_resolvable })} />
      {draft.auto_resolvable && (
        <Label>
          Сколько минут показатель должен быть в норме
          <Input
            type="number"
            min={0}
            value={toMinutes(draft.auto_resolve_window_sec)}
            onChange={(event) => set({ auto_resolve_window_sec: toSeconds(Number(event.target.value)) })}
          />
        </Label>
      )}
      <DeliveryToggles draft={draft} set={set} />
      <RuleSettings settings={settings} onChange={(rule_settings) => set({ rule_settings })} />
    </>
  );
}

/** Как алерт доходит до людей: уровни, сводка, срочность и рабочие часы. */
function DeliveryToggles({ draft, set }: OptionsProps) {
  return (
    <>
      <Toggle
        label="Сообщать всем уровням сразу"
        checked={draft.notify_all_levels ?? false}
        onChange={(notify_all_levels) => set({ notify_all_levels })}
      />
      <Toggle
        label="Можно объединять в сводку"
        checked={draft.digest_allowed ?? true}
        onChange={(digest_allowed) => set({ digest_allowed })}
      />
      <Toggle
        label="Срочный: одного личного кабинета мало"
        checked={draft.urgent ?? false}
        onChange={(urgent) => set({ urgent })}
      />
      <Toggle
        label="Только в рабочие часы: в другое время молчит"
        checked={draft.office_hours ?? false}
        onChange={(office_hours) => set({ office_hours })}
      />
    </>
  );
}

function Toggle({ label, checked, onChange }: { label: string; checked: boolean; onChange: (value: boolean) => void }) {
  return (
    <label className="flex items-center gap-3 self-end py-2 text-sm">
      <Switch checked={checked} onCheckedChange={onChange} />
      {label}
    </label>
  );
}

interface RuleSettingsProps {
  settings: Record<string, unknown>;
  onChange: (settings: Record<string, unknown>) => void;
}

/** Параметры правила (гистерезис, допуск setpoint): известные подписаны по-русски, прочие — ключом. */
function RuleSettings({ settings, onChange }: RuleSettingsProps) {
  return (
    <>
    {Object.entries(settings).map(([key, value]) => (
      <Label key={key}>
        {RULE_SETTING_LABELS[key] ?? key}
        <Input
          value={String(value)}
          onChange={(event) => {
            const raw = event.target.value;
            const parsed = raw.trim() !== "" && !Number.isNaN(Number(raw)) ? Number(raw) : raw;
            onChange({ ...settings, [key]: parsed });
          }}
        />
      </Label>
    ))}
    </>
  );
}
