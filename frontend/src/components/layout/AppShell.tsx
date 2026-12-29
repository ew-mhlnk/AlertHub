// Каркас консоли: боковое меню слева, сверху раздел и пользователь, справа — содержимое страницы.
import type { ReactNode } from "react";

import type { ConsoleSession, ConsoleUser } from "../../auth/session";
import { activeLink } from "../adminLinks";
import { Toaster } from "../ui/sonner";
import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";
import { useNavCounts } from "./useNavCounts";

interface AppShellProps {
  path: string;
  user: ConsoleUser;
  session: ConsoleSession;
  onNavigate: (path: string) => void;
  children: ReactNode;
}

export function AppShell({ path, user, session, onNavigate, children }: AppShellProps) {
  const counts = useNavCounts(session, user, path);
  return (
    <div className="flex h-screen overflow-hidden">
      <Sidebar path={path} roles={user.roles} counts={counts} onNavigate={onNavigate} />
      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar link={activeLink(path)} user={user} session={session} />
        <div className="flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-[1680px] p-6">{children}</div>
        </div>
      </div>
      <Toaster />
    </div>
  );
}
