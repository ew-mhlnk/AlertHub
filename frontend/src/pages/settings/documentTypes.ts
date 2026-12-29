// Какие типы документов не проверяются (параметр documents_unchecked_types, D-23): чтение и правка значения.
import type { DocumentType } from "../../api/admin";

export const UNCHECKED_TYPES_KEY = "documents_unchecked_types";
export type DocumentOwner = DocumentType["subject_kind"];
export type UncheckedTypes = Partial<Record<DocumentOwner, string[]>>;

export const DOCUMENT_OWNERS: Record<DocumentOwner, string> = {
  driver: "Водитель",
  tractor: "Тягач",
  trailer: "Прицеп",
};

/** Типы владельца по алфавиту. Выключенный тип виден, даже если его больше нет в TMS: иначе его не включить обратно. */
export function typesOf(owner: DocumentOwner, known: DocumentType[], unchecked: UncheckedTypes): string[] {
  const names = known.filter((type) => type.subject_kind === owner).map((type) => type.document_type);
  return [...new Set([...names, ...(unchecked[owner] ?? [])])].sort((a, b) => a.localeCompare(b, "ru"));
}

export function withChecked(unchecked: UncheckedTypes, owner: DocumentOwner, name: string, checked: boolean): UncheckedTypes {
  const others = (unchecked[owner] ?? []).filter((item) => item !== name);
  return { ...unchecked, [owner]: checked ? others : [...others, name].sort((a, b) => a.localeCompare(b, "ru")) };
}
