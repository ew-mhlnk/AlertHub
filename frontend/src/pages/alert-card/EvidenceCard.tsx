// Карточка «Температура и норма»: последнее значение словами, график и те же данные таблицей.
import { ThermometerIcon } from "lucide-react";
import { useState } from "react";

import type { AlertEvidence, EvidenceNorm } from "../../api/alerts";
import { formatTime } from "../../components/alertLabels";
import { EmptyState } from "../../components/ListState";
import { Button } from "../../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { cn } from "../../lib/utils";
import { degrees, deviationLabel, isOutside } from "./chartScale";
import { EvidenceChart } from "./EvidenceChart";

const TITLES: Record<EvidenceNorm["metric"], string> = {
  temperature: "Температура в камере",
  setpoint: "Setpoint установки",
};

export function EvidenceCard({ evidence, norm }: { evidence: AlertEvidence; norm: EvidenceNorm }) {
  const [asTable, setAsTable] = useState(false);
  const last = evidence.points.at(-1);
  return (
    <Card className="flex min-w-0 flex-col">
      <CardHeader className="flex-row flex-wrap items-center justify-between gap-x-4">
        <CardTitle>{TITLES[norm.metric]}</CardTitle>
        {last && (
          <Button variant="outline" size="sm" className="h-7 px-2 text-xs" onClick={() => setAsTable(!asTable)}>
            {asTable ? "Графиком" : "Таблицей"}
          </Button>
        )}
      </CardHeader>
      {last === undefined ? (
        <EmptyState icon={ThermometerIcon} title="Показаний нет" />
      ) : (
        <CardContent className="flex flex-1 flex-col justify-center gap-3">
          <p className="flex flex-wrap items-baseline gap-x-3 text-sm text-muted-foreground">
            <span className="text-2xl leading-8 font-semibold text-foreground" data-testid="last-value">
              {degrees(last.value)}
            </span>
            <span className={cn(isOutside(last.value, norm) && "font-medium text-destructive")}>
              {deviationLabel(last.value, norm)}
            </span>
            <span>последнее показание {formatTime(last.recorded_at)}</span>
          </p>
          {asTable ? (
            <PointsTable evidence={evidence} norm={norm} />
          ) : (
            <EvidenceChart evidence={evidence} norm={norm} />
          )}
          {!asTable && <Legend norm={norm} />}
        </CardContent>
      )}
    </Card>
  );
}

function Legend({ norm }: { norm: EvidenceNorm }) {
  const range = norm.low === norm.high ? degrees(norm.low) : `${degrees(norm.low)}…${degrees(norm.high)}`;
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
      <li className="flex items-center gap-1.5">
        <span aria-hidden className="h-2.5 w-4 rounded-[2px] bg-success/25" /> Норма {range}
        {norm.setpoint !== null && `, setpoint в заказе ${degrees(norm.setpoint)}`}
      </li>
      <li className="flex items-center gap-1.5">
        <span aria-hidden className="h-0.5 w-4 bg-foreground/70" /> В норме
      </li>
      <li className="flex items-center gap-1.5">
        <span aria-hidden className="h-0.5 w-4 bg-destructive" /> Вне нормы
      </li>
      <li className="flex items-center gap-1.5">
        <span aria-hidden className="size-2.5 rounded-full bg-destructive" /> Сработал алерт
      </li>
    </ul>
  );
}

/** Новые показания сверху. */
function PointsTable({ evidence, norm }: { evidence: AlertEvidence; norm: EvidenceNorm }) {
  return (
    <div className="max-h-60 overflow-y-auto rounded-md border">
      <table className="w-full text-sm">
        <thead className="sticky top-0 bg-muted text-xs text-muted-foreground">
          <tr>
            <th className="px-3 py-2 text-left font-medium">Время</th>
            <th className="px-3 py-2 text-left font-medium">Датчик</th>
            <th className="px-3 py-2 text-right font-medium">Значение</th>
            <th className="px-3 py-2 text-left font-medium">Отклонение</th>
          </tr>
        </thead>
        <tbody>
          {[...evidence.points].reverse().map((point) => (
            <tr key={`${point.recorded_at}:${point.sensor}:${point.value}`} className="border-t">
              <td className="px-3 py-1.5 whitespace-nowrap">{formatTime(point.recorded_at)}</td>
              <td className="px-3 py-1.5">{point.sensor}</td>
              <td className="px-3 py-1.5 text-right whitespace-nowrap">{degrees(point.value)}</td>
              <td className="px-3 py-1.5 whitespace-nowrap text-muted-foreground">
                {deviationLabel(point.value, norm)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
