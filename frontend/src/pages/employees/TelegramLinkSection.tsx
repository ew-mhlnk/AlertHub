// Привязка Telegram без поиска chat_id: сотрудник открывает ссылку, нажимает «Запустить», и бот запоминает его.
import { CheckIcon, CopyIcon, SendIcon } from "lucide-react";
import { useState } from "react";

import type { AdminApi } from "../../api/admin";
import type { Employee, MessengerLink } from "../../api/console";
import { formatTime } from "../../components/alertLabels";
import { Button } from "../../components/ui/button";
import { toast } from "../../components/ui/sonner";

export function TelegramLinkSection({ api, employee }: { api: AdminApi; employee: Employee }) {
  const [link, setLink] = useState<MessengerLink | null>(null);
  const [copied, setCopied] = useState(false);
  const create = async () => {
    const response = await api.createMessengerLink(employee.id);
    if (response.kind === "error") {
      toast.error(response.message);
      return;
    }
    setLink(response.data);
  };
  return (
    <section className="grid gap-2">
      <h3 className="text-sm font-semibold">Привязать Telegram</h3>
      <p className="text-sm text-muted-foreground">
        Отправьте сотруднику ссылку. Он откроет её в Telegram и нажмёт «Запустить», после этого уведомления пойдут ему.
      </p>
      {link === null ? (
        <Button variant="outline" className="w-fit" onClick={() => void create()}>
          <SendIcon /> Получить ссылку
        </Button>
      ) : (
        <div className="grid gap-1">
          <div className="flex items-center gap-2">
            <code data-testid="telegram-link" className="flex-1 truncate rounded-md border bg-muted px-3 py-2 text-xs">
              {link.url}
            </code>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void navigator.clipboard?.writeText(link.url).then(() => setCopied(true))}
            >
              {copied ? <CheckIcon /> : <CopyIcon />} {copied ? "Скопировано" : "Скопировать"}
            </Button>
          </div>
          <p className="text-xs text-muted-foreground">
            Ссылка одноразовая, действует до {formatTime(link.expires_at)}
          </p>
        </div>
      )}
    </section>
  );
}
