// «Кто получает»: для каждого типа алерта — уровни эскалации, кому, через какие каналы и за сколько ответить
// (справочник recipient_rules, FR-30, FR-40, FR-41). Сохранение — новая ревизия справочника с причиной.
import { PlusIcon, UsersIcon } from "lucide-react";
import { useState } from "react";

import type { AdminApi } from "../../api/admin";
import { ApiErrorView } from "../../components/ApiErrorView";
import { EmptyState, Loading } from "../../components/ListState";
import { PageHeader } from "../../components/PageHeader";
import { Button } from "../../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { EscalationSteps } from "../../components/EscalationSteps";
import { RoleIcon } from "../../components/RoleIcon";
import { LevelCard } from "./LevelCard";
import { escalationPlan, type AlertTypeRecord, type RecipientRuleRecord } from "./model";
import { SaveBar } from "./SaveBar";
import { TypeList } from "./TypeList";
import { useDirectoryDraft } from "./useDirectoryDraft";
import { useRoleTitles } from "./useRoleTitles";

interface RecipientsPageProps {
  api: AdminApi;
  canEdit: boolean;
}

export function RecipientsPage({ api, canEdit }: RecipientsPageProps) {
  const types = useDirectoryDraft<AlertTypeRecord>(api, "alert_types");
  const rules = useDirectoryDraft<RecipientRuleRecord>(api, "recipient_rules");
  const roles = useRoleTitles(api);
  const [selected, setSelected] = useState<string | null>(null);
  const current = selected ?? types.items?.[0]?.code ?? null;

  return (
    <>
      <PageHeader
        title="Кто получает уведомления"
        description="Выберите тип алерта и настройте уровни: кому сообщить сразу и кому, если никто не ответил вовремя."
      />
      <ApiErrorView error={types.loadError ?? rules.loadError} />
      {(types.items === null || rules.items === null) && <Loading />}
      {types.items !== null && rules.items !== null && (
        <div className="grid gap-4 lg:grid-cols-[18rem_minmax(0,1fr)]">
          <TypeList
            types={types.items}
            selected={current}
            onSelect={setSelected}
            badge={(code) => `${rules.items?.filter((rule) => rule.alert_type_code === code).length ?? 0} ур.`}
          />
          {current !== null && (
            <Levels
              type={types.items.find((type) => type.code === current)}
              code={current}
              rules={rules.items}
              roles={roles}
              setRules={rules.setItems}
              canEdit={canEdit}
            />
          )}
        </div>
      )}
      <SaveBar dirty={rules.dirty} canEdit={canEdit} onSave={rules.save} onReset={rules.reset} />
    </>
  );
}

interface LevelsProps {
  type: AlertTypeRecord | undefined;
  code: string;
  rules: RecipientRuleRecord[];
  roles: Record<string, string>;
  setRules: (update: (items: RecipientRuleRecord[]) => RecipientRuleRecord[]) => void;
  canEdit: boolean;
}

function Levels({ type, code, rules, roles, setRules, canEdit }: LevelsProps) {
  const levels = rules.filter((rule) => rule.alert_type_code === code).sort((a, b) => a.level - b.level);
  const replace = (level: number, next: RecipientRuleRecord | null) =>
    setRules((items) => {
      const others = items.filter((rule) => !(rule.alert_type_code === code && rule.level === level));
      return next === null ? renumber(others, code) : [...others, next];
    });
  const add = () =>
    setRules((items) => [
      ...items,
      {
        alert_type_code: code,
        level: levels.length,
        role: "manager",
        sla_sec: 900,
        reaction_required: true,
        channels: ["telegram"],
        fallback_channel: "mail",
      },
    ]);
  return (
    <section aria-label="Уровни" className="flex flex-col gap-4">
      <LevelsSummary type={type} code={code} rules={levels} roles={roles} />
      {levels.length === 0 && (
        <EmptyState icon={UsersIcon} title="Никто не получает этот алерт">
          Добавьте хотя бы один уровень, иначе алерт будет только в консоли.
        </EmptyState>
      )}
      {levels.map((rule, index) => (
        <LevelCard
          key={rule.level}
          rule={rule}
          roles={roles}
          index={index}
          readOnly={!canEdit}
          onChange={(next) => replace(rule.level, next)}
          onRemove={() => replace(rule.level, null)}
        />
      ))}
      {canEdit && (
        <Button variant="outline" className="self-start" onClick={add}>
          <PlusIcon /> Добавить уровень
        </Button>
      )}
    </section>
  );
}

/** Название типа, цепочка уровней и пояснение, как она работает. */
function LevelsSummary({ type, code, rules, roles }: Pick<LevelsProps, "type" | "code" | "rules" | "roles">) {
  const steps = escalationPlan(rules, type?.notify_all_levels ?? false, roles).map(({ role, ...step }) => ({
    ...step,
    icon: <RoleIcon role={role} />,
  }));
  return (
    <Card>
      <CardHeader>
        <CardTitle>{type?.title ?? code}</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {steps.length > 0 && <EscalationSteps steps={steps} />}
        <p className="text-muted-foreground">
          {type?.notify_all_levels
            ? "Для этого типа все уровни получают уведомление сразу, не дожидаясь ответа."
            : "Уровень 0 получает уведомление сразу. Если никто не ответил за отведённое время, алерт уходит следующему уровню."}
        </p>
        {type?.urgent && (
          <p className="text-muted-foreground">
            Это срочный алерт: одного личного кабинета мало, на каждом уровне нужен ещё один канал.
          </p>
        )}
      </CardContent>
    </Card>
  );
}

/** После удаления уровня номера идут подряд: 0, 1, 2. */
function renumber(items: RecipientRuleRecord[], code: string): RecipientRuleRecord[] {
  const own = items.filter((rule) => rule.alert_type_code === code).sort((a, b) => a.level - b.level);
  const others = items.filter((rule) => rule.alert_type_code !== code);
  return [...others, ...own.map((rule, index) => ({ ...rule, level: index }))];
}
