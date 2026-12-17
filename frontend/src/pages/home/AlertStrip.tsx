// Главный блок обзора — «самописец»: сколько алертов открыто сейчас и как они шли по часам за сутки.
// Столбец часа сложен из слоёв важности (снизу слабые, сверху критичные); подробности — при наведении или таблицей.
import { useMemo, useState } from "react";

import { SEVERITY_LABELS, SEVERITY_ORDER, SEVERITY_SWATCH } from "../../components/alertLabels";
import { Loading } from "../../components/ListState";
import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { cn } from "../../lib/utils";
import { bucketByHour, countBySeverity, hourLabel, type HourBucket } from "./alertStrip";
import { HourTable } from "./HourTable";
import type { AlertScanState } from "./useAlertScan";

interface AlertStripProps {
  open: AlertScanState;
  day: AlertScanState;
  now: number;
}

export function AlertStrip({ open, day, now }: AlertStripProps) {
  const [asTable, setAsTable] = useState(false);
  const buckets = useMemo(() => bucketByHour(day.items, now), [day.items, now]);
  const dayTotal = buckets.reduce((sum, bucket) => sum + bucket.total, 0);

  return (
    <Card className="mb-6 grid lg:grid-cols-[15rem_1fr]" aria-label="Сводка алертов">
      <OpenNow state={open} />
      <section aria-label="Алерты по часам" className="flex min-w-0 flex-col gap-4 p-6">
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <h2 className="text-sm font-semibold">
            Сработали за 24 часа
            {!day.loading && day.error === null && (
              <span className="ml-2 font-normal text-muted-foreground" data-testid="day-total">
                {day.truncated ? `не меньше ${dayTotal}` : dayTotal}
              </span>
            )}
          </h2>
          <div className="flex items-center gap-4">
            <Legend />
            <Button variant="ghost" size="sm" className="h-7 px-2 text-xs" onClick={() => setAsTable(!asTable)}>
              {asTable ? "Графиком" : "Таблицей"}
            </Button>
          </div>
        </div>
        {day.error !== null && <p className="py-6 text-sm text-destructive">{day.error}</p>}
        {day.error === null && day.loading && <Loading />}
        {day.error === null &&
          !day.loading &&
          (asTable ? <HourTable buckets={buckets} /> : <HourChart buckets={buckets} />)}
        {day.truncated && (
          <p className="text-xs text-muted-foreground">
            За сутки алертов больше, чем обзор читает за раз: показаны {day.items.length} самых новых.
          </p>
        )}
      </section>
    </Card>
  );
}

function OpenNow({ state }: { state: AlertScanState }) {
  const counts = countBySeverity(state.items);
  return (
    <section
      aria-label="Открыто сейчас"
      className="flex flex-col justify-between gap-6 rounded-t-[calc(var(--radius-xl)-1px)] border-b bg-sidebar p-6 lg:rounded-tr-none lg:rounded-l-[calc(var(--radius-xl)-1px)] text-sidebar-foreground lg:border-r lg:border-b-0"
    >
      <div>
        <h2 className="text-sm text-sidebar-foreground/70">Открыто сейчас</h2>
        <p
          className="mt-2 font-display text-5xl font-medium leading-none tracking-tight text-white"
          data-testid="open-total"
        >
          {state.loading ? "…" : state.error !== null ? "—" : state.items.length}
          {state.truncated && <span className="text-2xl text-sidebar-foreground/60">+</span>}
        </p>
        {state.error !== null && <p className="mt-2 text-xs text-sev-medium">{state.error}</p>}
      </div>
      <ul className="flex flex-col gap-2">
        {[...SEVERITY_ORDER].reverse().map((severity) => (
          <li key={severity} className="flex items-center gap-2.5 text-sm">
            <span aria-hidden className={cn("h-3.5 w-1 rounded-[2px]", SEVERITY_SWATCH[severity])} />
            <span className="flex-1">{SEVERITY_LABELS[severity]}</span>
            <span
              className={cn(
                "tabular-nums",
                counts[severity] > 0 ? "font-semibold text-white" : "text-sidebar-foreground/50",
              )}
            >
              {state.loading ? "" : counts[severity]}
            </span>
          </li>
        ))}
      </ul>
    </section>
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

const CHART_HEIGHT = 168;

function HourChart({ buckets }: { buckets: HourBucket[] }) {
  const max = Math.max(1, ...buckets.map((bucket) => bucket.total));
  const empty = buckets.every((bucket) => bucket.total === 0);
  return (
    <div>
      <div className="relative">
        <span className="absolute -top-1 left-0 -translate-y-full text-[11px] text-muted-foreground">{max}</span>
        <div
          className="recorder-paper relative flex items-end gap-[3px] border-b border-grid-strong"
          style={{ height: CHART_HEIGHT }}
        >
          <div
            aria-hidden
            className="pointer-events-none absolute inset-x-0 top-0 border-t border-dashed border-grid-strong"
          />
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
            <p className="absolute inset-0 flex items-center justify-center text-sm text-muted-foreground">
              За сутки алертов не было
            </p>
          )}
        </div>
      </div>
      <div className="mt-1.5 flex gap-[3px] text-[11px] text-muted-foreground">
        {buckets.map((bucket, index) => (
          <span key={bucket.start} className="flex-1 text-center whitespace-nowrap">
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
      {last && <div aria-hidden className="absolute inset-y-0 right-0 w-0.5 translate-x-[3px] bg-destructive/70" />}
      <div className="flex flex-col-reverse gap-[2px]" style={{ height: `${(bucket.total / max) * 100}%` }}>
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
      <div className="rounded-lg border bg-popover p-2.5 text-xs text-popover-foreground shadow-lg">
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
