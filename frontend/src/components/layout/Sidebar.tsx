// Боковое меню консоли: разделы по группам, активный пункт подсвечен. Ссылки — обычные <a>, переход без перезагрузки.
import { SirenIcon } from "lucide-react";

import type { ConsoleRole } from "../../auth/roles";
import { cn } from "../../lib/utils";
import type { NavCounts } from "./useNavCounts";
import { activeLink, linksFor, NAV_GROUPS, type AdminLink } from "../adminLinks";

interface SidebarProps {
  path: string;
  roles: ConsoleRole[];
  counts: NavCounts;
  onNavigate: (path: string) => void;
}

export function Sidebar({ path, roles, counts, onNavigate }: SidebarProps) {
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
        className="flex h-14 shrink-0 items-center gap-2.5 border-b border-sidebar-border px-6 text-foreground outline-none focus-visible:ring-2 focus-visible:ring-primary"
      >
        <SirenIcon className="size-5 text-primary" />
        <span className="text-base font-semibold">Alert Hub</span>
      </a>
      <nav aria-label="Разделы" className="flex flex-1 flex-col gap-4 overflow-y-auto px-3 py-4">
        <NavList links={top} active={active} counts={counts} onNavigate={onNavigate} />
        {NAV_GROUPS.map((group) => {
          const groupLinks = links.filter((link) => link.group === group);
          return (
            groupLinks.length > 0 && (
              <div key={group}>
                <p className="px-3 pb-1 text-xs text-muted-foreground">{group}</p>
                <NavList links={groupLinks} active={active} counts={counts} onNavigate={onNavigate} />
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
  counts: NavCounts;
  onNavigate: (path: string) => void;
}

function NavList({ links, active, counts, onNavigate }: NavListProps) {
  return (
    <ul className="flex flex-col gap-0.5">
      {links.map((link) => {
        const Icon = link.icon;
        const current = link === active;
        const count = counts[link.path];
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
                "flex items-center gap-2.5 rounded-md px-3 py-1.5 text-sm outline-none transition-colors hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-primary",
                current &&
                  "bg-sidebar-accent font-medium text-sidebar-accent-foreground hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
              )}
            >
              <Icon className={cn("size-4", current ? "text-sidebar-accent-foreground" : "text-muted-foreground")} />
              <span className="min-w-0 flex-1 truncate">{link.label}</span>
              {count && (
                <span
                  data-testid="nav-count"
                  title={count.hint}
                  className="rounded-full bg-destructive px-1.5 text-xs leading-5 font-semibold text-destructive-foreground"
                >
                  <span aria-hidden>{count.text}</span>
                  <span className="sr-only">{count.hint}</span>
                </span>
              )}
            </a>
          </li>
        );
      })}
    </ul>
  );
}
