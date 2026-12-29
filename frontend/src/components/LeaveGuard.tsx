// Защита несохранённых правок: страница сообщает, что они есть, а уход с неё сначала спрашивает подтверждение.
import { createContext, use, useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { Button } from "./ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "./ui/dialog";

interface Guard {
  /** Отмечает правки; возвращает функцию, которая отметку снимает. */
  hold: () => () => void;
  /** Выполняет уход сразу или после подтверждения. Возвращает false, если пришлось спросить. */
  leave: (proceed: () => void) => boolean;
}

const LeaveGuardContext = createContext<Guard>({
  hold: () => () => undefined,
  leave: (proceed) => {
    proceed();
    return true;
  },
});

/** Пока dirty, уход со страницы и закрытие вкладки браузера требуют подтверждения. */
export function useUnsavedChanges(dirty: boolean): void {
  const { hold } = use(LeaveGuardContext);
  useEffect(() => (dirty ? hold() : undefined), [dirty, hold]);
}

export function useLeave(): Guard["leave"] {
  return use(LeaveGuardContext).leave;
}

function warnBeforeUnload(event: BeforeUnloadEvent) {
  event.preventDefault();
}

export function LeaveGuardProvider({ children }: { children: ReactNode }) {
  const holds = useRef(0);
  const [pending, setPending] = useState<{ proceed: () => void } | null>(null);
  const hold = useCallback(() => {
    holds.current += 1;
    window.addEventListener("beforeunload", warnBeforeUnload);
    return () => {
      holds.current -= 1;
      if (holds.current === 0) {
        window.removeEventListener("beforeunload", warnBeforeUnload);
      }
    };
  }, []);
  const leave = useCallback((proceed: () => void) => {
    if (holds.current === 0) {
      proceed();
      return true;
    }
    setPending({ proceed });
    return false;
  }, []);
  const guard = useMemo(() => ({ hold, leave }), [hold, leave]);
  const stay = () => setPending(null);
  return (
    <LeaveGuardContext value={guard}>
      {children}
      <Dialog open={pending !== null} onOpenChange={(open) => !open && stay()}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Уйти без сохранения?</DialogTitle>
            <DialogDescription>На странице есть несохранённые изменения. Если уйти, они пропадут.</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => {
                stay();
                pending?.proceed();
              }}
            >
              Уйти без сохранения
            </Button>
            <Button onClick={stay}>Остаться</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </LeaveGuardContext>
  );
}
