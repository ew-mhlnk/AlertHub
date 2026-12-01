// Цветные метки статуса и важности алерта.
import type { AlertStatus } from "../api/alerts";
import {
  ALERT_STATUS_LABELS,
  ALERT_STATUS_VARIANTS,
  ASSIGNMENT_STATUS_LABELS,
  ASSIGNMENT_STATUS_VARIANTS,
  SEVERITY_LABELS,
  SEVERITY_VARIANTS,
} from "./alertLabels";
import { Badge } from "./ui/badge";

export function AlertStatusBadge({ status }: { status: AlertStatus }) {
  return <Badge variant={ALERT_STATUS_VARIANTS[status]}>{ALERT_STATUS_LABELS[status]}</Badge>;
}

export function SeverityBadge({ severity }: { severity: string }) {
  return (
    <Badge variant={SEVERITY_VARIANTS[severity] ?? "neutral"} className={severity === "critical" ? "font-semibold" : ""}>
      {SEVERITY_LABELS[severity] ?? severity}
    </Badge>
  );
}

export function AssignmentStatusBadge({ status }: { status: string }) {
  return (
    <Badge variant={ASSIGNMENT_STATUS_VARIANTS[status] ?? "neutral"}>{ASSIGNMENT_STATUS_LABELS[status] ?? status}</Badge>
  );
}
