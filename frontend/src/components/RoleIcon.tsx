// Значок роли получателя: водитель, менеджер, диспетчер. У добавленных в справочник ролей значок общий.
import {
  BriefcaseIcon,
  HeadsetIcon,
  IdCardIcon,
  ShieldIcon,
  UserCogIcon,
  UserIcon,
  WrenchIcon,
  type LucideIcon,
} from "lucide-react";

const ICONS: Record<string, LucideIcon> = {
  driver: IdCardIcon,
  manager: BriefcaseIcon,
  dispatcher: HeadsetIcon,
  security: ShieldIcon,
  tech: WrenchIcon,
  admin: UserCogIcon,
};

export function RoleIcon({ role }: { role: string }) {
  const Icon = ICONS[role] ?? UserIcon;
  return <Icon aria-hidden className="size-4 shrink-0" />;
}
