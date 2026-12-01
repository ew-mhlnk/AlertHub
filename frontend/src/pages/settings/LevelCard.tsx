// Один уровень эскалации: кому, за сколько минут ответить, по каким каналам и куда, если канал не сработал.
import { Trash2Icon } from "lucide-react";

import { CheckboxList } from "../../components/CheckboxList";
import { Button } from "../../components/ui/button";
import { Card, CardContent } from "../../components/ui/card";
import { FieldHint, Input, Label, NativeSelect } from "../../components/ui/input";
import { Switch } from "../../components/ui/switch";
import {
  CHANNELS,
  formatDuration,
  RECIPIENT_ROLE_LABELS,
  toMinutes,
  toSeconds,
  type Channel,
  type RecipientRole,
  type RecipientRuleRecord,
} from "./model";

interface LevelCardProps {
  rule: RecipientRuleRecord;
  index: number;
  readOnly: boolean;
  onChange: (rule: RecipientRuleRecord) => void;
  onRemove: () => void;
}

export function LevelCard({ rule, index, readOnly, onChange, onRemove }: LevelCardProps) {
  const set = (patch: Partial<RecipientRuleRecord>) => onChange({ ...rule, ...patch });
  return (
    <Card data-testid="level-card">
      <div className="flex items-center gap-3 border-b px-5 py-3">
        <span className="flex size-7 items-center justify-center rounded-full bg-primary/10 text-xs font-semibold text-primary">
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
      <CardContent className="grid gap-5 md:grid-cols-2">
        <fieldset disabled={readOnly} className="grid gap-4">
          <Label>
            Кому
            <NativeSelect value={rule.role} onChange={(event) => set({ role: event.target.value as RecipientRole })}>
              {Object.entries(RECIPIENT_ROLE_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </NativeSelect>
          </Label>
          <Label>
            Срок ответа, минут
            <Input
              type="number"
              min={0}
              step={1}
              value={toMinutes(rule.sla_sec)}
              onChange={(event) => set({ sla_sec: toSeconds(Number(event.target.value)) })}
            />
          </Label>
          <label className="flex items-center gap-3 text-sm">
            <Switch
              checked={rule.reaction_required}
              disabled={readOnly}
              onCheckedChange={(checked) => set({ reaction_required: checked })}
            />
            Ответ обязателен для закрытия алерта
          </label>
        </fieldset>
        <ChannelsField rule={rule} readOnly={readOnly} onChange={set} />
      </CardContent>
    </Card>
  );
}

interface ChannelsFieldProps {
  rule: RecipientRuleRecord;
  readOnly: boolean;
  onChange: (patch: Partial<RecipientRuleRecord>) => void;
}

function ChannelsField({ rule, readOnly, onChange }: ChannelsFieldProps) {
  const fallbackOptions = CHANNELS.filter((channel) => !rule.channels.includes(channel.value));
  return (
    <fieldset disabled={readOnly} className="grid gap-4">
      <div>
        <p className="mb-1.5 text-sm font-medium">Куда слать</p>
        <CheckboxList
          options={CHANNELS}
          selected={rule.channels}
          columns={2}
          onChange={(channels) =>
            onChange({
              channels,
              fallback_channel: channels.includes(rule.fallback_channel as Channel) ? null : (rule.fallback_channel ?? null),
            })
          }
        />
        {rule.channels.length === 0 && <FieldHint className="text-destructive">Выберите хотя бы один канал</FieldHint>}
      </div>
      <Label>
        Если не доставлено — запасной канал
        <NativeSelect
          value={rule.fallback_channel ?? ""}
          onChange={(event) => onChange({ fallback_channel: (event.target.value || null) as Channel | null })}
        >
          <option value="">Нет</option>
          {fallbackOptions.map((channel) => (
            <option key={channel.value} value={channel.value}>
              {channel.label}
            </option>
          ))}
        </NativeSelect>
      </Label>
    </fieldset>
  );
}
