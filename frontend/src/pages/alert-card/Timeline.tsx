// Журнал алерта: события по времени в виде ленты.
import { useCallback } from "react";

import type { AlertsApi, TimelineEntry } from "../../api/alerts";
import { formatTime, TIMELINE_EVENT_LABELS } from "../../components/alertLabels";
import { LoadMore } from "../../components/ListState";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { usePagedList } from "../../components/usePagedList";

const ACTOR_LABELS: Record<string, string> = { api_client: "клиент API", user: "пользователь" };

export function Timeline({ api, alertId }: { api: AlertsApi; alertId: string }) {
  const load = useCallback((cursor: string | null) => api.getTimeline(alertId, cursor), [api, alertId]);
  const timeline = usePagedList<TimelineEntry>(load);
  return (
    <Card>
      <CardHeader>
        <CardTitle>Журнал</CardTitle>
      </CardHeader>
      <CardContent>
        {timeline.error !== null && (
          <p role="alert" className="text-sm text-destructive">
            {timeline.error}
          </p>
        )}
        {!timeline.loading && timeline.error === null && timeline.items.length === 0 && (
          <p className="text-sm text-muted-foreground">Событий пока нет</p>
        )}
        <ol className="relative ml-1.5 border-l">
          {timeline.items.map((entry) => (
            <li key={entry.id} data-testid="timeline-entry" className="relative pb-4 pl-5 last:pb-0">
              <span className="absolute top-1.5 -left-[5.5px] size-2.5 rounded-full border-2 border-card bg-primary" />
              <p className="text-sm font-medium">{TIMELINE_EVENT_LABELS[entry.event] ?? entry.event}</p>
              <p className="text-xs text-muted-foreground">
                {formatTime(entry.recorded_at)}
                {entry.actor_type && entry.actor_type !== "system"
                  ? ` · ${entry.actor_id ?? ACTOR_LABELS[entry.actor_type] ?? entry.actor_type}`
                  : ""}
              </p>
            </li>
          ))}
        </ol>
      </CardContent>
      <LoadMore loading={timeline.loading} hasMore={timeline.hasMore} onMore={timeline.loadMore} />
    </Card>
  );
}
