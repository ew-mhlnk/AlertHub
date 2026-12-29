// Поле ввода, многострочное поле и подпись в стиле shadcn/ui.
import type { ComponentProps } from "react";

import { cn } from "../../lib/utils";

const FIELD =
  "w-full min-w-0 rounded-md border border-input bg-card px-3 text-sm shadow-xs transition-[color,box-shadow] outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/30 disabled:cursor-not-allowed disabled:opacity-50 aria-invalid:border-destructive";

export function Input({ className, type, ...props }: ComponentProps<"input">) {
  return <input type={type} data-slot="input" className={cn(FIELD, "h-9 py-1", className)} {...props} />;
}

export function Textarea({ className, ...props }: ComponentProps<"textarea">) {
  return <textarea data-slot="textarea" className={cn(FIELD, "min-h-20 py-2", className)} {...props} />;
}

/** Обычный select браузера, оформленный как остальные поля: работает с клавиатуры и в тестах без хитростей. */
export function NativeSelect({ className, ...props }: ComponentProps<"select">) {
  return <select data-slot="select" className={cn(FIELD, "select-chevron h-9 truncate py-1 pr-8 cursor-pointer", className)} {...props} />;
}

export function Label({ className, ...props }: ComponentProps<"label">) {
  return (
    <label
      data-slot="label"
      className={cn("flex flex-col gap-1.5 text-sm font-medium leading-none select-none", className)}
      {...props}
    />
  );
}

/** Подсказка под полем. */
export function FieldHint({ className, ...props }: ComponentProps<"p">) {
  return <p className={cn("text-xs text-muted-foreground", className)} {...props} />;
}
