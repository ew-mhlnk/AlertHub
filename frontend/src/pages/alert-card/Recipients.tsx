// Получатели алерта по уровням эскалации: статус реакции, срок и кнопка «Отправить ещё раз» для оператора.
import { SendIcon, UsersIcon } from "lucide-react";

import type { AlertDetails, AlertsApi, Assignment } from "../../api/alerts";
import type { ApiFailure } from "../../api/http";
import { AssignmentStatusBadge } from "../../components/AlertBadges";
import { formatTime } from "../../components/alertLabels";
import { EmptyState } from "../../components/ListState";
import { ReasonDialog } from "../../components/ReasonDialog";
import { Button } from "../../components/ui/button";
import { Card, CardHeader, CardTitle } from "../../components/ui/card";
import { toast } from "../../components/ui/sonner";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../../components/ui/table";

interface RecipientsProps {
  alert: AlertDetails;
  api: AlertsApi;
  canOperate: boolean;
  onChanged: () => void;
}

export function Recipients({ alert, api, canOperate, onChanged }: RecipientsProps) {
  const resend = (assignmentId: string) => async (reason: string) => {
    const response = await api.resendNotification(alert.id, assignmentId, reason);
    if (response.kind === "error") {
      return response;
    }
    toast.success("Уведомление поставлено в очередь отправки");
    onChanged();
    return null;
  };
  return (
    <Card className="flex min-w-0 flex-col overflow-hidden">
      <CardHeader>
        <CardTitle>Получатели</CardTitle>
      </CardHeader>
      {alert.assignments.length === 0 && <EmptyState icon={UsersIcon} title="Получателей нет" />}
      {alert.assignments.length > 0 && (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Уровень</TableHead>
              <TableHead>Сотрудник</TableHead>
              <TableHead>Реакция</TableHead>
              <TableHead>Когда / срок</TableHead>
              {canOperate && <TableHead />}
            </TableRow>
          </TableHeader>
          <TableBody>
            {alert.assignments.map((assignment) => (
              <RecipientRow
                key={assignment.id}
                assignment={assignment}
                onResend={canOperate ? resend(assignment.id) : null}
              />
            ))}
          </TableBody>
        </Table>
      )}
    </Card>
  );
}

interface RowProps {
  assignment: Assignment;
  onResend: ((reason: string) => Promise<ApiFailure | null>) | null;
}

function RecipientRow({ assignment, onResend }: RowProps) {
  return (
    <TableRow data-testid="recipient">
      <TableCell>{assignment.level}</TableCell>
      <TableCell>
        {assignment.employee_name ?? "сотрудник"}
        {assignment.comment && (
          <p className="text-xs text-muted-foreground">«{assignment.comment}»</p>
        )}
      </TableCell>
      <TableCell>
        <AssignmentStatusBadge status={assignment.status} />
      </TableCell>
      <TableCell className="text-xs text-muted-foreground">
        {assignment.reacted_at ? formatTime(assignment.reacted_at) : `до ${formatTime(assignment.sla_deadline)}`}
      </TableCell>
      {onResend && (
        <TableCell className="text-right">
          <ReasonDialog
            trigger={
              <Button variant="ghost" size="sm">
                <SendIcon /> Повторить
              </Button>
            }
            title="Повторить уведомление"
            description={`Уведомление уйдёт сотруднику «${assignment.employee_name ?? "сотрудник"}» ещё раз.`}
            confirmLabel="Отправить"
            onConfirm={onResend}
          />
        </TableCell>
      )}
    </TableRow>
  );
}
