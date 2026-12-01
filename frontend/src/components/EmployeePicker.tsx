// Выбор сотрудника поиском по ФИО, почте или телефону: справочники хранят только ID, а люди помнят имена.
import { useEffect, useState } from "react";

import type { ConsoleApi, Employee } from "../api/console";
import { useEmployeeNames } from "../pages/settings/useEmployeeNames";
import { cn } from "../lib/utils";
import { Input } from "./ui/input";

interface EmployeePickerProps {
  api: ConsoleApi;
  value: string;
  onChange: (employeeId: string) => void;
  placeholder?: string;
}

export function EmployeePicker({
  api,
  value,
  onChange,
  placeholder = "Начните вводить ФИО или почту",
}: EmployeePickerProps) {
  const names = useEmployeeNames(api, value === "" ? [] : [value]);
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  const found = useEmployeeSearch(api, open ? text : "");
  const selected = value === "" ? "" : (names.get(value) ?? "…");
  return (
    <div className="relative">
      <Input
        value={open ? text : selected}
        placeholder={placeholder}
        aria-label="Сотрудник"
        onFocus={() => {
          setText("");
          setOpen(true);
        }}
        onBlur={() => window.setTimeout(() => setOpen(false), 150)}
        onChange={(event) => setText(event.target.value)}
      />
      {open && text.trim().length >= 2 && (
        <ul className="absolute z-50 mt-1 max-h-64 w-full overflow-auto rounded-md border bg-popover p-1 text-sm shadow-md">
          {found.length === 0 && <li className="px-2 py-1.5 text-muted-foreground">Никого не нашли</li>}
          {found.map((employee) => (
            <li key={employee.id}>
              <button
                type="button"
                className={cn(
                  "flex w-full flex-col items-start rounded-sm px-2 py-1.5 text-left hover:bg-accent",
                  employee.id === value && "bg-accent",
                )}
                onMouseDown={(event) => event.preventDefault()}
                onClick={() => {
                  onChange(employee.id);
                  setOpen(false);
                }}
              >
                <span>{employee.full_name ?? "без имени"}</span>
                <span className="text-xs text-muted-foreground">{employee.email ?? employee.phone ?? employee.id}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function useEmployeeSearch(api: ConsoleApi, text: string): Employee[] {
  const [found, setFound] = useState<Employee[]>([]);
  const q = text.trim();
  useEffect(() => {
    if (q.length < 2) {
      return;
    }
    let cancelled = false;
    const timer = window.setTimeout(() => {
      void api.listEmployees({ query: q, cursor: null }).then((response) => {
        if (!cancelled) {
          setFound(response.kind === "ok" ? response.data.items.slice(0, 20) : []);
        }
      });
    }, 250);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [api, q]);
  return found;
}
