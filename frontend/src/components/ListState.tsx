// Общие состояния списков: загрузка, пусто, «Показать ещё».
import { Loader2Icon, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { Button } from "./ui/button";

export function Loading({ text = "Загрузка…" }: { text?: string }) {
  return (
    <p className="flex items-center justify-center gap-2 py-8 text-sm text-muted-foreground">
      <Loader2Icon className="size-4 animate-spin" /> {text}
    </p>
  );
}

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  children?: ReactNode;
}

export function EmptyState({ icon: Icon, title, children }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center flex-1 gap-2 px-6 py-10 text-center">
      <span className="flex size-10 items-center justify-center rounded-full bg-muted">
        <Icon className="size-5 text-muted-foreground" />
      </span>
      <p className="font-medium">{title}</p>
      {children && <div className="max-w-md text-sm text-muted-foreground">{children}</div>}
    </div>
  );
}

interface LoadMoreProps {
  loading: boolean;
  hasMore: boolean;
  onMore: () => void;
}

/** Нижняя строка списка: крутилка во время загрузки или кнопка следующей страницы. */
export function LoadMore({ loading, hasMore, onMore }: LoadMoreProps) {
  if (loading) {
    return <Loading />;
  }
  if (!hasMore) {
    return null;
  }
  return (
    <div className="flex justify-center border-t py-3">
      <Button variant="outline" size="sm" onClick={onMore}>
        Показать ещё
      </Button>
    </div>
  );
}
