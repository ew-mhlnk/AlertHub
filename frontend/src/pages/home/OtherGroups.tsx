// Строка под «Горят сейчас»: сколько открыто по документам и служебных. Ссылка ведёт на вкладку списка.
import type { AlertCategory, AlertSummary } from "../../api/alerts";
import { CATEGORY_LABELS } from "../../components/alertLabels";
import { Button } from "../../components/ui/button";

/** Группа → вкладка. Просьбы по заказам показаны отдельным блоком. */
const GROUP_TABS: [AlertCategory, string][] = [
  ["documents", "documents"],
  ["service", "service"],
];

export function OtherGroups({ alerts, onOpenTab }: { alerts: AlertSummary[]; onOpenTab: (tab: string) => void }) {
  const groups = GROUP_TABS.map(([category, tab]) => ({
    category,
    tab,
    count: alerts.filter((alert) => alert.category === category).length,
  })).filter(({ count }) => count > 0);
  if (groups.length === 0) {
    return null;
  }
  return (
    <p className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t px-4 py-2.5 text-xs text-muted-foreground">
      Ещё открыто:
      {groups.map(({ category, tab, count }) => (
        <Button key={category} variant="link" size="sm" className="h-auto p-0 text-xs" onClick={() => onOpenTab(tab)}>
          {CATEGORY_LABELS[category]} {count}
        </Button>
      ))}
    </p>
  );
}
