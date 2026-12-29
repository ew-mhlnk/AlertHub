// Верх обзора: плитки «сколько открыто сейчас» по важности и график, как алерты срабатывали по часам за сутки.
// Столбец часа сложен из слоёв важности (снизу слабые, сверху критичные); подробности — при наведении или таблицей.
import { useMemo, useState, type ReactNode } from "react";

import { SEVERITY_LABELS, SEVERITY_ORDER, SEVERITY_SWATCH } from "../../components/alertLabels";
import { Loading } from "../../components/ListState";
import { Button } from "../../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { cn } from "../../lib/utils";
import { axisMax, bucketByHour, countBySeverity, hourLabel, type HourBucket } from "./alertStrip";
import { HourTable } from "./HourTable";
import type { AlertScanState } from "./useAlertScan";

/** Плитки одной высоты: всего открыто и отдельно каждая важность. */
export function OpenTiles({ open }: { open: AlertScanState }) {
  const counts = countBySeverity(open.items);
  const value = (count: number) => (open.loading ? "…" : open.error !== null ? "—" : count);
  return (
    <section aria-label="Открыто сейчас">
      <ul className="grid grid-cols-2 gap-4 md:grid-cols-5">
        <Tile label="Открыто сейчас">
          <span data-testid="open-total">
            {value(open.items.length)}
            {open.truncated && "+"}
          </span>
        </Tile>
        {[...SEVERITY_ORDER].reverse().map((severity) => (
          <Tile key={severity} label={SEVERITY_LABELS[severity] ?? severity} swatch={SEVERITY_SWATCH[severity]}>
            <span className={cn(counts[severity] === 0 && "text-muted-foreground")}>{value(counts[severity])}</span>
          </Tile>
        ))}
      </ul>
    </section>
  );
}

function Tile({ label, swatch, children }: { label: string; swatch?: string | undefined; children: ReactNode }) {
  return (
    <li className="rounded-lg border bg-card px-4 py-3">
      <p className="flex items-center gap-2 text-sm text-muted-foreground">
        {swatch !== undefined && <span aria-hidden className={cn("h-3 w-1 rounded-[2px]", swatch)} />}
        {label}
      </p>
      <p className="mt-1 text-2xl leading-8 font-semibold">{children}</p>
    </li>
  );
}

export function DayChart({ day, now }: { day: AlertScanState; now: number }) {
  const [asTable, setAsTable] = useState(false);
  const buckets = useMemo(() => bucketByHour(day.items, now), [day.items, now]);
  const dayTotal = buckets.reduce((sum, bucket) => sum + bucket.total, 0);
  return (
    <Card className="flex min-w-0 flex-col">
      <CardHeader className="flex-row flex-wrap items-center justify-between gap-x-4">
        <CardTitle>
          Сработали за 24 часа
          {!day.loading && day.error === null && (
            <span className="ml-2 font-normal text-muted-foreground" data-testid="day-total">
              {day.truncated ? `не меньше ${dayTotal}` : dayTotal}
            </span>
          )}
        </CardTitle>
        <div className="flex items-center gap-4">
          <Legend />
          <Button variant="outline" size="sm" className="h-7 px-2 text-xs" onClick={() => setAsTable(!asTable)}>
            {asTable ? "Графиком" : "Таблицей"}
          </Button>
        </div>
      </CardHeader>
      <CardContent className="flex min-h-60 flex-1 flex-col justify-center gap-3">
        {day.error !== null && <p className="text-sm text-destructive">{day.error}</p>}
        {day.error === null && day.loading && <Loading />}
        {day.error === null &&
          !day.loading &&
          (asTable ? <HourTable buckets={buckets} /> : <HourChart buckets={buckets} />)}
        {day.truncated && (
          <p className="text-xs text-muted-foreground">
            За сутки алертов больше, чем обзор читает за раз: показаны {day.items.length} самых новых.
          </p>
        )}
      </CardContent>
    </Card>
  );
}

function Legend() {
  return (
    <ul aria-label="Важность" className="hidden items-center gap-3 text-xs text-muted-foreground sm:flex">
      {SEVERITY_ORDER.map((severity) => (
        <li key={severity} className="flex items-center gap-1.5">
          <span aria-hidden className={cn("size-2.5 rounded-[2px]", SEVERITY_SWATCH[severity])} />
          {SEVERITY_LABELS[severity]}
        </li>
      ))}
    </ul>
  );
}

const CHART_HEIGHT = 176;

function HourChart({ buckets }: { buckets: HourBucket[] }) {
  const max = axisMax(Math.max(...buckets.map((bucket) => bucket.total)));
  const empty = buckets.every((bucket) => bucket.total === 0);
  return (
    <div className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-2 text-xs text-muted-foreground">
      <div aria-hidden className="relative w-6 text-right" style={{ height: CHART_HEIGHT }}>
        {[max, max / 2, 0].map((tick) => (
          <span key={tick} className="absolute right-0 translate-y-1/2" style={{ bottom: `${(tick / max) * 100}%` }}>
            {tick}
          </span>
        ))}
      </div>
      <div className="relative flex items-end gap-1 border-b border-grid-strong" style={{ height: CHART_HEIGHT }}>
        <div aria-hidden className="pointer-events-none absolute inset-x-0 top-0 border-t border-grid" />
        <div aria-hidden className="pointer-events-none absolute inset-x-0 top-1/2 border-t border-grid" />
        {buckets.map((bucket, index) => (
          <HourColumn
            key={bucket.start}
            bucket={bucket}
            max={max}
            last={index === buckets.length - 1}
            flip={index >= buckets.length / 2}
          />
        ))}
        {empty && (
          <p className="absolute inset-0 flex items-center justify-center text-sm">За сутки алертов не было</p>
        )}
      </div>
      <div aria-hidden className="col-start-2 mt-1.5 flex h-4 gap-1">
        {buckets.map((bucket, index) => (
          <span key={bucket.start} className="flex min-w-0 flex-1 justify-center whitespace-nowrap">
            {index === buckets.length - 1 ? "сейчас" : index % 3 === 0 ? hourLabel(bucket.start) : ""}
          </span>
        ))}
      </div>
    </div>
  );
}

interface HourColumnProps {
  bucket: HourBucket;
  max: number;
  last: boolean;
  /** Подсказка слева от столбца, чтобы не уйти за правый край. */
  flip: boolean;
}

function HourColumn({ bucket, max, last, flip }: HourColumnProps) {
  const range = `${hourLabel(bucket.start)}–${last ? "сейчас" : hourLabel(bucket.start + 3_600_000)}`;
  const summary = SEVERITY_ORDER.filter((severity) => bucket.counts[severity] > 0)
    .map((severity) => `${SEVERITY_LABELS[severity]}: ${bucket.counts[severity]}`)
    .join(", ");
  return (
    <div
      tabIndex={0}
      role="img"
      aria-label={`${range}: ${bucket.total}${summary ? ` (${summary})` : ""}`}
      className="group relative flex h-full flex-1 flex-col justify-end outline-none"
    >
      {/* Цель наведения — весь столбец по высоте, а не только закрашенная часть. */}
      <div
        aria-hidden
        className="absolute inset-0 rounded-t-sm group-hover:bg-foreground/5 group-focus-visible:bg-foreground/5"
      />
      <div className="mx-auto flex w-full max-w-6 flex-col-reverse gap-[2px]" style={{ height: `${(bucket.total / max) * 100}%` }}>
        {SEVERITY_ORDER.map(
          (severity, index) =>
            bucket.counts[severity] > 0 && (
              <div
                key={severity}
                className={cn(
                  SEVERITY_SWATCH[severity],
                  "min-h-[3px]",
                  topSeverity(bucket) === index && "rounded-t-[3px]",
                )}
                style={{ flexGrow: bucket.counts[severity] }}
              />
            ),
        )}
      </div>
      <Tooltip range={range} bucket={bucket} flip={flip} />
    </div>
  );
}

/** Слой, который лежит сверху столбца: ему скругляются верхние углы. */
function topSeverity(bucket: HourBucket): number {
  return SEVERITY_ORDER.reduce((top, severity, index) => (bucket.counts[severity] > 0 ? index : top), -1);
}

function Tooltip({ range, bucket, flip }: { range: string; bucket: HourBucket; flip: boolean }) {
  return (
    <div
      aria-hidden
      className={cn(
        "pointer-events-none absolute top-2 z-10 hidden w-40 group-hover:block group-focus-visible:block",
        flip ? "right-full mr-2" : "left-full ml-2",
      )}
    >
      <div className="rounded-md border bg-popover p-2.5 text-xs text-popover-foreground shadow-lg">
        <p className="mb-1.5 flex justify-between font-medium">
          <span>{range}</span>
          <span>{bucket.total}</span>
        </p>
        {bucket.total === 0 && <p className="text-muted-foreground">Алертов не было</p>}
        <ul className="flex flex-col gap-1">
          {[...SEVERITY_ORDER].reverse().map(
            (severity) =>
              bucket.counts[severity] > 0 && (
                <li key={severity} className="flex items-center gap-1.5">
                  <span className={cn("size-2 rounded-[2px]", SEVERITY_SWATCH[severity])} />
                  <span className="flex-1 text-muted-foreground">{SEVERITY_LABELS[severity]}</span>
                  {bucket.counts[severity]}
                </li>
              ),
          )}
        </ul>
      </div>
    </div>
  );
}
