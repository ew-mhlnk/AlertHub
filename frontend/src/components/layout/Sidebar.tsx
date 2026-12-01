// Боковое меню консоли: разделы по группам, активный пункт подсвечен. Ссылки — обычные <a>, переход без перезагрузки.
import { SirenIcon } from "lucide-react";

import type { ConsoleRole } from "../../auth/roles";
import { cn } from "../../lib/utils";
import { activeLink, linksFor, NAV_GROUPS, type AdminLink } from "../adminLinks";

interface SidebarProps {
  path: string;
  roles: ConsoleRole[];
  onNavigate: (path: string) => void;
}

export function Sidebar({ path, roles, onNavigate }: SidebarProps) {
  const links = linksFor(roles);
  const active = activeLink(path);
  const top = links.filter((link) => link.group === undefined);
  return (
    <aside className="flex h-full w-60 shrink-0 flex-col border-r border-sidebar-border bg-sidebar text-sidebar-foreground">
      <a
        href="/"
        onClick={(event) => {
          event.preventDefault();
          onNavigate("/");
        }}
        className="flex h-14 items-center gap-2 px-4 font-semibold"
      >
        <span className="flex size-7 items-center justify-center rounded-md bg-primary text-primary-foreground">
          <SirenIcon className="size-4" />
        </span>
        Alert Hub
      </a>
      <nav aria-label="Разделы" className="flex flex-1 flex-col gap-4 overflow-y-auto px-2 py-2">
        <NavList links={top} active={active} onNavigate={onNavigate} />
        {NAV_GROUPS.map((group) => {
          const groupLinks = links.filter((link) => link.group === group);
          return (
            groupLinks.length > 0 && (
              <div key={group}>
                <p className="px-2 pb-1 text-xs font-semibold text-muted-foreground">{group}</p>
                <NavList links={groupLinks} active={active} onNavigate={onNavigate} />
              </div>
            )
          );
        })}
      </nav>
    </aside>
  );
}

interface NavListProps {
  links: AdminLink[];
  active: AdminLink | undefined;
  onNavigate: (path: string) => void;
}

function NavList({ links, active, onNavigate }: NavListProps) {
  return (
    <ul className="flex flex-col gap-0.5">
      {links.map((link) => {
        const Icon = link.icon;
        const current = link === active;
        return (
          <li key={link.path}>
            <a
              href={link.path}
              aria-current={current ? "page" : undefined}
              onClick={(event) => {
                event.preventDefault();
                onNavigate(link.path);
              }}
              className={cn(
                "flex items-center gap-2.5 rounded-md px-2 py-1.5 text-sm transition-colors hover:bg-sidebar-accent",
                current && "bg-sidebar-accent font-semibold text-foreground",
              )}
            >
              <Icon className="size-4 text-muted-foreground" />
              {link.label}
            </a>
          </li>
        );
      })}
    </ul>
  );
}
