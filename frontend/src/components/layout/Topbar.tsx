// Верхняя полоса: раздел, переключатель темы и меню пользователя с ролями и выходом.
import { LogOutIcon, MoonIcon, SunIcon } from "lucide-react";
import { useState } from "react";

import { ROLE_LABELS } from "../../auth/roles";
import type { ConsoleSession, ConsoleUser } from "../../auth/session";
import type { AdminLink } from "../adminLinks";
import { Badge } from "../ui/badge";
import { Button } from "../ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "../ui/dropdown-menu";
import { isDark, toggleTheme } from "./theme";

interface TopbarProps {
  link: AdminLink | undefined;
  user: ConsoleUser;
  session: ConsoleSession;
}

export function Topbar({ link, user, session }: TopbarProps) {
  const [dark, setDark] = useState(isDark);
  return (
    <header className="flex h-14 shrink-0 items-center justify-between gap-4 border-b bg-card px-6">
      <p className="text-sm text-muted-foreground">
        {link?.group !== undefined && <span>{link.group} / </span>}
        <span className="text-foreground">{link?.label ?? "Alert Hub"}</span>
      </p>
      <div className="flex items-center gap-1">
        <Button
          variant="ghost"
          size="icon-sm"
          aria-label={dark ? "Светлая тема" : "Тёмная тема"}
          onClick={() => {
            toggleTheme();
            setDark(isDark());
          }}
        >
          {dark ? <SunIcon /> : <MoonIcon />}
        </Button>
        <UserMenu user={user} session={session} />
      </div>
    </header>
  );
}

function UserMenu({ user, session }: { user: ConsoleUser; session: ConsoleSession }) {
  const initials = user.name
    .split(/\s+/)
    .map((part) => /\p{L}/u.exec(part)?.[0] ?? "")
    .join("")
    .slice(0, 2)
    .toUpperCase();
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="sm" className="gap-2 px-1.5">
          <span className="flex size-7 items-center justify-center rounded-full bg-primary text-xs font-semibold text-primary-foreground">
            {initials}
          </span>
          <span className="hidden sm:inline">{user.name}</span>
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuLabel>
          <p className="font-medium">{user.name}</p>
          <div className="mt-1.5 flex flex-wrap gap-1">
            {user.roles.map((role) => (
              <Badge key={role} variant="neutral">
                {ROLE_LABELS[role]}
              </Badge>
            ))}
          </div>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => void session.signOut()}>
          <LogOutIcon /> Выйти
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
