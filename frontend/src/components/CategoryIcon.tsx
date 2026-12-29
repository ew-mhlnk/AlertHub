// Значок группы типа алерта: груз, документы, заполнение заказа, связь, служебные. Название группы — в подсказке и для диктора.
import { ClipboardPenIcon, FileTextIcon, RadioTowerIcon, TruckIcon, WrenchIcon, type LucideIcon } from "lucide-react";

import type { AlertCategory } from "../api/alerts";
import { cn } from "../lib/utils";
import { CATEGORY_LABELS } from "./alertLabels";

const ICONS: Record<AlertCategory, LucideIcon> = {
  cargo: TruckIcon,
  documents: FileTextIcon,
  order: ClipboardPenIcon,
  link: RadioTowerIcon,
  service: WrenchIcon,
};

interface CategoryIconProps {
  category: AlertCategory;
  className?: string;
  /** Название группы написано рядом: повторять его для диктора не нужно. */
  decorative?: boolean;
}

export function CategoryIcon({ category, className, decorative = false }: CategoryIconProps) {
  const Icon = ICONS[category];
  return (
    <span title={CATEGORY_LABELS[category]} className={cn("inline-flex shrink-0 text-muted-foreground", className)}>
      <Icon aria-hidden className="size-4" />
      {!decorative && <span className="sr-only">{CATEGORY_LABELS[category]}</span>}
    </span>
  );
}
