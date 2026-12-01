// Всплывающие уведомления «Сохранено», «Ошибка» (sonner, как в shadcn/ui).
import { Toaster as Sonner, toast } from "sonner";

export { toast };

export function Toaster() {
  const dark = document.documentElement.classList.contains("dark");
  return <Sonner theme={dark ? "dark" : "light"} position="bottom-right" richColors closeButton />;
}
