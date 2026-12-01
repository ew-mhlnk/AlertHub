// Выпадающий список из словаря «значение → подпись»: короче, чем перечислять option вручную.
import type { ComponentProps } from "react";

import { NativeSelect } from "./input";

interface ChoiceProps<Value extends string> extends Omit<ComponentProps<"select">, "value" | "onChange"> {
  value: Value;
  labels: Record<Value, string>;
  onChange: (value: Value) => void;
}

export function Choice<Value extends string>({ value, labels, onChange, ...props }: ChoiceProps<Value>) {
  return (
    <NativeSelect value={value} onChange={(event) => onChange(event.target.value as Value)} {...props}>
      {(Object.entries(labels) as [Value, string][]).map(([option, label]) => (
        <option key={option} value={option}>
          {label}
        </option>
      ))}
    </NativeSelect>
  );
}
