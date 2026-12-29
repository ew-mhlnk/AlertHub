// Где сработал алерт: ссылка на карту и расстояние до ближайшей точки рейса. Карта открывается только по нажатию.
import { MapPinIcon } from "lucide-react";

import type { EvidencePosition } from "../../api/alerts";

const SITE_LABELS = { loading: "погрузки", unloading: "выгрузки" } as const;

export function Place({ position }: { position: EvidencePosition }) {
  const site = position.nearest_site;
  return (
    <span className="flex flex-col items-end gap-0.5">
      <a
        href={mapUrl(position)}
        target="_blank"
        rel="noreferrer"
        className="inline-flex items-center gap-1 text-primary hover:underline"
      >
        <MapPinIcon aria-hidden className="size-4" /> Открыть на карте
      </a>
      {site && (
        <span className="text-xs text-muted-foreground">
          {distanceLabel(site.distance_m)} от точки {SITE_LABELS[site.kind]}
        </span>
      )}
    </span>
  );
}

export function mapUrl({ lat, lon }: Pick<EvidencePosition, "lat" | "lon">): string {
  return `https://www.google.com/maps?q=${lat},${lon}`;
}

/** «350 м», «4,2 км», «128 км». */
export function distanceLabel(meters: number): string {
  if (meters < 1000) {
    return `${meters} м`;
  }
  const km = meters / 1000;
  return `${(km < 10 ? Math.round(km * 10) / 10 : Math.round(km)).toLocaleString("ru-RU")} км`;
}
