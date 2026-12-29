// График показаний алерта: полоса нормы, линия факта (вне нормы — красная) и точка срабатывания.
// Подробности — наведением или стрелками влево и вправо.
import { useId, useState, type KeyboardEvent, type PointerEvent } from "react";

import type { AlertEvidence, EvidenceNorm, EvidencePoint } from "../../api/alerts";
import { formatClock } from "../../components/alertLabels";
import { useWidth } from "../../components/useWidth";
import { cn } from "../../lib/utils";
import { chartScale, degrees, deviationLabel, isOutside, seriesBySensor, type ChartScale } from "./chartScale";

const HEIGHT = 208;
const PAD = { top: 12, right: 12, bottom: 24, left: 52 };

export function EvidenceChart({ evidence, norm }: { evidence: AlertEvidence; norm: EvidenceNorm }) {
  const { points } = evidence;
  const [ref, width] = useWidth<HTMLDivElement>();
  const [active, setActive] = useState<number | null>(null);
  const plot = plotOf(chartScale(points, norm), width);

  const move = (event: PointerEvent<SVGSVGElement>) => {
    const left = event.clientX - event.currentTarget.getBoundingClientRect().left;
    setActive(nearestIndex(points.map(plot.at), left));
  };
  const step = (event: KeyboardEvent) => {
    const shift = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (shift !== undefined) {
      event.preventDefault();
      setActive((current) => Math.min(points.length - 1, Math.max(0, (current ?? points.length) + shift)));
    }
  };
  const triggered = points.find((point) => Date.parse(point.recorded_at) === Date.parse(evidence.triggered_at));
  const selected = active === null ? undefined : points[active];
  return (
    <div
      ref={ref}
      tabIndex={0}
      role="group"
      aria-label="График показаний. Стрелки влево и вправо — по показаниям"
      onKeyDown={step}
      onBlur={() => setActive(null)}
      className="relative rounded-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      <svg
        width={width}
        height={HEIGHT}
        role="img"
        aria-label={`Норма от ${degrees(norm.low)} до ${degrees(norm.high)}, показаний ${points.length}`}
        className="block touch-pan-y"
        onPointerMove={move}
        onPointerLeave={() => setActive(null)}
      >
        <Axes plot={plot} />
        <NormAndLines points={points} norm={norm} plot={plot} />
        {triggered && <TriggerMark left={plot.at(triggered)} top={plot.y(triggered.value)} />}
        {selected && <Cursor left={plot.at(selected)} top={plot.y(selected.value)} />}
      </svg>
      {selected && (
        <PointTooltip
          point={selected}
          norm={norm}
          left={plot.at(selected)}
          width={width}
          showSensor={new Set(points.map((point) => point.sensor)).size > 1}
        />
      )}
    </div>
  );
}

function nearestIndex(positions: number[], left: number): number | null {
  let best: number | null = null;
  positions.forEach((position, index) => {
    if (best === null || Math.abs(position - left) < Math.abs((positions[best] ?? 0) - left)) {
      best = index;
    }
  });
  return best;
}

/** Перевод значений в пиксели для текущей ширины. */
interface Plot {
  scale: ChartScale;
  width: number;
  x: (time: number) => number;
  y: (value: number) => number;
  at: (point: EvidencePoint) => number;
}

function plotOf(scale: ChartScale, width: number): Plot {
  const x = (time: number) =>
    PAD.left + ((time - scale.from) / (scale.to - scale.from)) * (width - PAD.left - PAD.right);
  const y = (value: number) =>
    PAD.top + ((scale.max - value) / (scale.max - scale.min)) * (HEIGHT - PAD.top - PAD.bottom);
  return { scale, width, x, y, at: (point) => x(Date.parse(point.recorded_at)) };
}

function NormAndLines({ points, norm, plot }: { points: EvidencePoint[]; norm: EvidenceNorm; plot: Plot }) {
  const clipId = useId();
  const { width, y, at } = plot;
  const top = y(norm.high);
  const bottom = y(norm.low);
  return (
    <>
      <defs>
        {/* Красная линия видна только выше и ниже полосы нормы. */}
        <clipPath id={clipId}>
          <rect x={0} y={0} width={width} height={top} />
          <rect x={0} y={bottom} width={width} height={HEIGHT - bottom} />
        </clipPath>
      </defs>
      <rect
        x={PAD.left}
        y={top}
        width={width - PAD.left - PAD.right}
        height={Math.max(2, bottom - top)}
        className="fill-success/15"
      />
      {seriesBySensor(points).map(([sensor, items]) => {
        const path = items.map((point) => `${at(point)},${y(point.value)}`).join(" ");
        return (
          <g key={sensor} fill="none" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round">
            <polyline points={path} className="stroke-foreground/70" />
            <polyline points={path} clipPath={`url(#${clipId})`} className="stroke-destructive" />
          </g>
        );
      })}
    </>
  );
}

function TriggerMark({ left, top }: { left: number; top: number }) {
  return (
    <g data-testid="trigger-point">
      <VerticalLine left={left} dashed className="stroke-destructive/60" />
      <circle cx={left} cy={top} r={5} strokeWidth={2} className="fill-destructive stroke-card" />
    </g>
  );
}

function Cursor({ left, top }: { left: number; top: number }) {
  return (
    <g>
      <VerticalLine left={left} className="stroke-grid-strong" />
      <circle cx={left} cy={top} r={4} strokeWidth={2} className="fill-foreground stroke-card" />
    </g>
  );
}

function VerticalLine({ left, dashed = false, className }: { left: number; dashed?: boolean; className: string }) {
  return (
    <line
      x1={left}
      x2={left}
      y1={PAD.top}
      y2={HEIGHT - PAD.bottom}
      strokeDasharray={dashed ? "3 3" : undefined}
      className={className}
    />
  );
}

/** Сетка с градусами слева и временем снизу. */
function Axes({ plot: { scale, width, x, y } }: { plot: Plot }) {
  const count = Math.max(2, Math.min(6, Math.floor(width / 130)));
  const times = Array.from(
    { length: count },
    (_, index) => scale.from + ((scale.to - scale.from) * index) / (count - 1),
  );
  return (
    <g aria-hidden className="text-xs">
      {scale.ticks.map((tick) => (
        <g key={tick}>
          <line x1={PAD.left} x2={width - PAD.right} y1={y(tick)} y2={y(tick)} className="stroke-grid" />
          <text x={PAD.left - 8} y={y(tick)} dy="0.32em" textAnchor="end" className="fill-muted-foreground">
            {degrees(tick)}
          </text>
        </g>
      ))}
      {times.map((time, index) => (
        <text
          key={time}
          x={x(time)}
          y={HEIGHT - 6}
          textAnchor={index === 0 ? "start" : index === count - 1 ? "end" : "middle"}
          className="fill-muted-foreground"
        >
          {formatClock(time, scale.to)}
        </text>
      ))}
    </g>
  );
}

interface PointTooltipProps {
  point: EvidencePoint;
  norm: EvidenceNorm;
  left: number;
  width: number;
  showSensor: boolean;
}

function PointTooltip({ point, norm, left, width, showSensor }: PointTooltipProps) {
  return (
    <div
      role="status"
      className="pointer-events-none absolute top-2 z-10 w-48 rounded-md border bg-popover p-2.5 text-xs text-popover-foreground shadow-lg"
      style={left > width / 2 ? { right: width - left + 10 } : { left: left + 10 }}
    >
      <p className="text-sm font-semibold">{degrees(point.value)}</p>
      <p className={cn(isOutside(point.value, norm) ? "text-destructive" : "text-muted-foreground")}>
        {deviationLabel(point.value, norm)}
      </p>
      <p className="mt-1 text-muted-foreground">
        {new Date(point.recorded_at).toLocaleString("ru-RU")}
        {showSensor && `, датчик ${point.sensor}`}
      </p>
    </div>
  );
}
