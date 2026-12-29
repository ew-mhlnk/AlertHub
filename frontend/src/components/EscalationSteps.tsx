// Цепочка эскалации слева направо: кто за кем получает алерт. Общий вид для карточки алерта и «Кто получает».
import { ChevronRightIcon } from "lucide-react";
import { Fragment, type ReactNode } from "react";

import { cn } from "../lib/utils";

export type StepTone = "done" | "waiting" | "missed" | "idle" | "next";

export interface EscalationStep {
  level: number;
  title: string;
  tone: StepTone;
  /** Короткая строка под названием: состояние или время. */
  note: ReactNode;
  children?: ReactNode;
}

const CIRCLE: Record<StepTone, string> = {
  done: "bg-success/12 text-success",
  waiting: "bg-warning/15 text-warning",
  missed: "bg-destructive/12 text-destructive",
  idle: "bg-secondary text-secondary-foreground",
  next: "border border-dashed border-input text-muted-foreground",
};

export function EscalationSteps({ steps }: { steps: EscalationStep[] }) {
  return (
    <ol aria-label="Цепочка эскалации" className="flex flex-col gap-2 md:flex-row md:items-stretch">
      {steps.map((step, index) => (
        <Fragment key={step.level}>
          {index > 0 && (
            <li aria-hidden className="flex items-center justify-center text-muted-foreground">
              <ChevronRightIcon className="size-4 rotate-90 md:rotate-0" />
            </li>
          )}
          <li
            data-testid="escalation-step"
            data-tone={step.tone}
            className={cn("min-w-0 flex-1 rounded-md border p-3", step.tone === "next" && "border-dashed")}
          >
            <div className="flex items-start gap-2.5">
              <span
                className={cn(
                  "mt-1 flex size-7 shrink-0 items-center justify-center rounded-full text-xs font-semibold",
                  CIRCLE[step.tone],
                )}
              >
                {step.level}
              </span>
              <div className="min-w-0">
                <p className="truncate text-sm font-medium" title={step.title}>
                  {step.title}
                </p>
                <div className="text-xs text-muted-foreground">{step.note}</div>
              </div>
            </div>
            {step.children}
          </li>
        </Fragment>
      ))}
    </ol>
  );
}
