"""Параметр documents_unchecked_types: какие типы документов не проверять (D-23).

Формат: {"driver": ["Польская виза D"], "tractor": [], "trailer": []}. Чего здесь нет, то проверяется.
"""

from collections.abc import Mapping

from alert_hub.domain.models.document import DocumentType, SubjectKind

UNCHECKED_TYPES_KEY = "documents_unchecked_types"


class UncheckedDocumentsError(ValueError):
    """Параметр записан с ошибкой: неизвестный владелец или не список названий."""


def parse_unchecked_documents(raw: object) -> frozenset[DocumentType]:
    """Разбирает параметр. Ошибка формата — UncheckedDocumentsError."""
    if not isinstance(raw, Mapping):
        raise UncheckedDocumentsError("нужен объект «владелец → список типов»")
    types: set[DocumentType] = set()
    for kind, names in raw.items():
        if kind not in set(SubjectKind):
            raise UncheckedDocumentsError(f"неизвестный владелец документа {kind}")
        if not isinstance(names, list) or not all(isinstance(name, str) and name for name in names):
            raise UncheckedDocumentsError(f"у {kind} нужен список названий типов")
        types.update(DocumentType(SubjectKind(kind), name) for name in names)
    return frozenset(types)
