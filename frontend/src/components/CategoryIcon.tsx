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

/** Цвет группы: у значка и у полосы заголовка. */
const TEXT: Record<AlertCategory, string> = {
  cargo: "text-cat-cargo",
  documents: "text-cat-documents",
  order: "text-cat-order",
  link: "text-cat-link",
  service: "text-cat-service",
};

const HEADING: Record<AlertCategory, string> = {
  cargo: "bg-cat-cargo/10",
  documents: "bg-cat-documents/10",
  order: "bg-cat-order/10",
  link: "bg-cat-link/10",
  service: "bg-cat-service/10",
};

/** Название группы над её типами: значок и бледная подложка цвета группы. */
export function CategoryHeading({ category, className }: { category: AlertCategory; className?: string }) {
  return (
    <h3 className={cn("flex items-center gap-2 px-2 py-1.5 text-xs font-semibold", HEADING[category], className)}>
      <CategoryIcon category={category} decorative /> {CATEGORY_LABELS[category]}
    </h3>
  );
}

interface CategoryIconProps {
  category: AlertCategory;
  className?: string;
  /** Название группы написано рядом: повторять его для диктора не нужно. */
  decorative?: boolean;
}

export function CategoryIcon({ category, className, decorative = false }: CategoryIconProps) {
  const Icon = ICONS[category];
  return (
    <span title={CATEGORY_LABELS[category]} className={cn("inline-flex shrink-0", TEXT[category], className)}>
      <Icon aria-hidden className="size-4" />
      {!decorative && <span className="sr-only">{CATEGORY_LABELS[category]}</span>}
    </span>
  );
}
