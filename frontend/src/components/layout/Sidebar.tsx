// Боковое меню консоли («кабина», тёмное в обеих темах): разделы по группам, активный пункт отмечен полосой. Ссылки — обычные <a>, переход без перезагрузки.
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
        className="flex h-16 items-center gap-2.5 px-5 text-white outline-none focus-visible:ring-2 focus-visible:ring-primary"
      >
        <SirenIcon className="size-5 text-sev-medium" />
        <span className="font-display text-[15px] font-semibold tracking-tight">
          Alert
          <span className="font-light text-sidebar-foreground/70">Hub</span>
        </span>
      </a>
      <nav aria-label="Разделы" className="flex flex-1 flex-col gap-5 overflow-y-auto px-3 pt-1 pb-4">
        <NavList links={top} active={active} onNavigate={onNavigate} />
        {NAV_GROUPS.map((group) => {
          const groupLinks = links.filter((link) => link.group === group);
          return (
            groupLinks.length > 0 && (
              <div key={group}>
                <p className="px-3 pb-1.5 text-xs text-sidebar-foreground/50">{group}</p>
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
                "relative flex items-center gap-2.5 rounded-md px-3 py-1.5 text-sm outline-none transition-colors hover:bg-sidebar-accent hover:text-white focus-visible:ring-2 focus-visible:ring-primary",
                current &&
                  "bg-sidebar-accent font-medium text-white before:absolute before:inset-y-1.5 before:-left-3 before:w-[3px] before:rounded-r before:bg-primary",
              )}
            >
              <Icon className={cn("size-4", current ? "text-primary" : "text-sidebar-foreground/55")} />
              {link.label}
            </a>
          </li>
        );
      })}
    </ul>
  );
}
