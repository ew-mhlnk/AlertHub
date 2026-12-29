// Один уровень эскалации: кому, за сколько минут ответить, по каким каналам и куда, если канал не сработал.
import { Trash2Icon } from "lucide-react";

import { levelTone } from "../../components/levelTone";
import { cn } from "../../lib/utils";
import { CheckboxList } from "../../components/CheckboxList";
import { Button } from "../../components/ui/button";
import { Card, CardContent } from "../../components/ui/card";
import { Choice } from "../../components/ui/choice";
import { FieldHint, Input, Label, NativeSelect } from "../../components/ui/input";
import { Switch } from "../../components/ui/switch";
import { CHANNELS, formatDuration, toMinutes, toSeconds, type Channel, type RecipientRuleRecord } from "./model";
import { withCurrent } from "./useRoleTitles";

interface LevelCardProps {
  rule: RecipientRuleRecord;
  roles: Record<string, string>;
  index: number;
  readOnly: boolean;
  onChange: (rule: RecipientRuleRecord) => void;
  onRemove: () => void;
}

export function LevelCard({ rule, roles, index, readOnly, onChange, onRemove }: LevelCardProps) {
  const tone = levelTone(rule.level);
  const set = (patch: Partial<RecipientRuleRecord>) => onChange({ ...rule, ...patch });
  return (
    <Card data-testid="level-card">
      <div className={cn("flex items-center gap-3 min-h-12 rounded-t-lg border-b px-4 py-2", tone.surface)}>
        <span className={cn("flex size-7 items-center justify-center rounded-full text-xs font-semibold", tone.circle)}>
          {rule.level}
        </span>
        <p className="flex-1 text-sm">
          <span className="font-medium">{index === 0 ? "Сразу" : "Если выше никто не ответил"}</span>
          <span className="text-muted-foreground"> · ответить за {formatDuration(rule.sla_sec)}</span>
        </p>
        {!readOnly && (
          <Button variant="ghost" size="icon-sm" aria-label="Удалить уровень" onClick={onRemove}>
            <Trash2Icon />
          </Button>
        )}
      </div>
      <CardContent>
        <fieldset disabled={readOnly} className="grid gap-4">
          <LevelFields rule={rule} roles={roles} onChange={set} />
          <ChannelsField rule={rule} onChange={set} />
          <label className="flex items-center gap-3 text-sm">
            <Switch
              checked={rule.reaction_required}
              disabled={readOnly}
              onCheckedChange={(checked) => set({ reaction_required: checked })}
            />
            Ответ обязателен для закрытия алерта
          </label>
        </fieldset>
      </CardContent>
    </Card>
  );
}

interface FieldsProps {
  rule: RecipientRuleRecord;
  onChange: (patch: Partial<RecipientRuleRecord>) => void;
}

/** Три поля в одну строку: подписи и поля стоят на одной высоте. */
function LevelFields({ rule, roles, onChange }: FieldsProps & { roles: Record<string, string> }) {
  return (
    <div className="grid gap-4 md:grid-cols-3">
      <Label>
        Кому
        <Choice value={rule.role} labels={withCurrent(roles, rule.role)} onChange={(role) => onChange({ role })} />
      </Label>
      <Label>
        Срок ответа, минут
        <Input
          type="number"
          min={0}
          step={1}
          value={toMinutes(rule.sla_sec)}
          onChange={(event) => onChange({ sla_sec: toSeconds(Number(event.target.value)) })}
        />
      </Label>
      <Label>
        Запасной канал, если не доставлено
        <NativeSelect
          value={rule.fallback_channel ?? ""}
          onChange={(event) => onChange({ fallback_channel: (event.target.value || null) as Channel | null })}
        >
          <option value="">Нет</option>
          {CHANNELS.filter((channel) => !rule.channels.includes(channel.value)).map((channel) => (
            <option key={channel.value} value={channel.value}>
              {channel.label}
            </option>
          ))}
        </NativeSelect>
      </Label>
    </div>
  );
}

function ChannelsField({ rule, onChange }: FieldsProps) {
  return (
    <div>
      <p className="mb-1.5 text-sm leading-none font-medium">Куда слать</p>
      <CheckboxList
        options={CHANNELS}
        selected={rule.channels}
        inline
        onChange={(channels) =>
          onChange({
            channels,
            fallback_channel: channels.includes(rule.fallback_channel as Channel)
              ? null
              : (rule.fallback_channel ?? null),
          })
        }
      />
      {rule.channels.length === 0 && <FieldHint className="text-destructive">Выберите хотя бы один канал</FieldHint>}
    </div>
  );
}
