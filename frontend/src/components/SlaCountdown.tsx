// Живой счётчик срока ответа: подпись и полоска. Серая — время есть, жёлтая — скоро выйдет, красная — просрочен.
import type { ResponseDeadline } from "../api/alerts";
import { cn } from "../lib/utils";
import { formatTime } from "./alertLabels";
import { slaView, type SlaTone } from "./slaTime";

const TEXT: Record<SlaTone, string> = {
  calm: "text-foreground",
  soon: "font-medium text-warning",
  overdue: "font-medium text-destructive",
};
const BAR: Record<SlaTone, string> = {
  calm: "bg-muted-foreground/60",
  soon: "bg-warning",
  overdue: "bg-destructive",
};

interface SlaCountdownProps {
  deadline: ResponseDeadline;
  now: number;
  className?: string;
}

export function SlaCountdown({ deadline, now, className }: SlaCountdownProps) {
  const view = slaView(deadline, now);
  return (
    <div
      data-testid="sla"
      data-tone={view.tone}
      className={cn("w-40", className)}
      title={`Ответить до ${formatTime(deadline.due_at)}`}
    >
      <p className={cn("text-sm leading-5 whitespace-nowrap", TEXT[view.tone])}>{view.label}</p>
      <div aria-hidden className="mt-1 h-1 overflow-hidden rounded-full bg-secondary">
        <div className={cn("h-full rounded-full", BAR[view.tone])} style={{ width: `${view.share * 100}%` }} />
      </div>
    </div>
  );
}
