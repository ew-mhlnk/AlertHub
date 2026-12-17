// Цветные метки статуса и важности алерта.
import type { AlertStatus } from "../api/alerts";
import {
  ALERT_STATUS_LABELS,
  ALERT_STATUS_VARIANTS,
  ASSIGNMENT_STATUS_LABELS,
  ASSIGNMENT_STATUS_VARIANTS,
  SEVERITY_LABELS,
  SEVERITY_SWATCH,
} from "./alertLabels";
import { cn } from "../lib/utils";
import { Badge } from "./ui/badge";

export function AlertStatusBadge({ status }: { status: AlertStatus }) {
  return <Badge variant={ALERT_STATUS_VARIANTS[status]}>{ALERT_STATUS_LABELS[status]}</Badge>;
}

/** Важность: столбик цвета шкалы «нагрева» и подпись; цвет никогда не единственный признак. */
export function SeverityBadge({ severity }: { severity: string }) {
  return (
    <span
      data-slot="severity"
      className={cn(
        "inline-flex w-fit shrink-0 items-center gap-1.5 whitespace-nowrap text-xs",
        severity === "critical" ? "font-semibold" : "font-medium",
      )}
    >
      <span aria-hidden className={cn("h-3 w-1 rounded-[2px]", SEVERITY_SWATCH[severity] ?? "bg-sev-low")} />
      {SEVERITY_LABELS[severity] ?? severity}
    </span>
  );
}

export function AssignmentStatusBadge({ status }: { status: string }) {
  return (
    <Badge variant={ASSIGNMENT_STATUS_VARIANTS[status] ?? "neutral"}>
      {ASSIGNMENT_STATUS_LABELS[status] ?? status}
    </Badge>
  );
}
