// Эскалация алерта: кому ушло, кто ответил, чей ответ ждём и кто следующий. Оператор может повторить уведомление.
import { SendIcon, UsersIcon } from "lucide-react";

import type { AlertDetails, AlertsApi, Assignment } from "../../api/alerts";
import type { ApiFailure } from "../../api/http";
import { AssignmentStatusBadge } from "../../components/AlertBadges";
import { CLOSED_ALERT_STATUSES, formatTime } from "../../components/alertLabels";
import { EscalationSteps, type EscalationStep } from "../../components/EscalationSteps";
import { EmptyState } from "../../components/ListState";
import { ReasonDialog } from "../../components/ReasonDialog";
import { SlaCountdown } from "../../components/SlaCountdown";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { toast } from "../../components/ui/sonner";
import { useNow } from "../../components/useNow";
import { nextLevels, reachedLevels } from "./escalationView";

interface EscalationProps {
  alert: AlertDetails;
  api: AlertsApi;
  canOperate: boolean;
  onChanged: () => void;
}

export function Escalation({ alert, api, canOperate, onChanged }: EscalationProps) {
  const now = useNow(5000);
  const closed = CLOSED_ALERT_STATUSES.includes(alert.status);
  const resend = (assignmentId: string) => async (reason: string) => {
    const response = await api.resendNotification(alert.id, assignmentId, reason);
    if (response.kind === "error") {
      return response;
    }
    toast.success("Уведомление поставлено в очередь отправки");
    onChanged();
    return null;
  };
  const reached: EscalationStep[] = reachedLevels(alert, closed).map(({ assignments, ...step }) => ({
    ...step,
    children: (
      <ul className="mt-3 flex flex-col gap-3 border-t pt-3">
        {assignments.map((assignment) => (
          <Recipient
            key={assignment.id}
            assignment={assignment}
            closed={closed}
            onResend={canOperate && !closed ? resend(assignment.id) : null}
          />
        ))}
      </ul>
    ),
  }));
  const next: EscalationStep[] = nextLevels(alert, now).map((level) => ({ ...level, tone: "next" }));
  const steps = [...reached, ...next];
  return (
    <Card>
      <CardHeader className="flex-row flex-wrap items-center justify-between gap-x-6">
        <CardTitle>Кому сообщили</CardTitle>
        {alert.response_deadline && <SlaCountdown deadline={alert.response_deadline} now={now} />}
      </CardHeader>
      {reached.length === 0 && <EmptyState icon={UsersIcon} title="Получателей нет" />}
      {steps.length > 0 && (
        <CardContent>
          <EscalationSteps steps={steps} />
        </CardContent>
      )}
    </Card>
  );
}

interface RecipientProps {
  assignment: Assignment;
  closed: boolean;
  onResend: ((reason: string) => Promise<ApiFailure | null>) | null;
}

function Recipient({ assignment, closed, onResend }: RecipientProps) {
  const name = assignment.employee_name ?? "сотрудник";
  return (
    <li data-testid="recipient" className="flex flex-col gap-1.5 text-sm">
      <span className="truncate" title={name}>
        {name}
      </span>
      <div className="flex min-h-7 flex-wrap items-center gap-x-2 gap-y-1">
        {closed && assignment.status === "pending" ? (
          <Badge variant="neutral">Ответ не понадобился</Badge>
        ) : (
          <AssignmentStatusBadge status={assignment.status} />
        )}
        {onResend && (
          <ReasonDialog
            trigger={
              <Button variant="ghost" size="sm" className="h-7 px-2 text-xs">
                <SendIcon /> Повторить
              </Button>
            }
            title="Повторить уведомление"
            description={`Уведомление уйдёт сотруднику «${name}» ещё раз.`}
            confirmLabel="Отправить"
            onConfirm={onResend}
          />
        )}
      </div>
      <span className="text-xs text-muted-foreground">
        {assignment.reacted_at
          ? `ответ ${formatTime(assignment.reacted_at)}`
          : `срок ответа до ${formatTime(assignment.sla_deadline)}`}
      </span>
      {assignment.comment && <p className="text-xs text-muted-foreground">«{assignment.comment}»</p>}
    </li>
  );
}
