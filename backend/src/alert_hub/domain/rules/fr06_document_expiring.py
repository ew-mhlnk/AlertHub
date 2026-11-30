"""FR-6: документ истекает — до конца срока не больше N дней, N по типу документа (ТЗ 4.1, 5.8)."""

from datetime import date

from alert_hub.domain.models.document import DocumentRecord
from alert_hub.domain.rules.fr05_document_expired import is_document_expired

DOCUMENT_EXPIRING_CODE = "FR-6"


def is_document_expiring(record: DocumentRecord, check_date: date, warn_days: int) -> bool:
    """True, если документ ещё действует, но осталось не больше warn_days дней.

    Граница включительно: при warn_days = 14 документ, действующий ещё ровно 14 дней, уже даёт предупреждение
    («истекает в ближайшие 14 дней»). warn_days = 0 — предупреждение только в последний день действия.
    Просроченный документ — это FR-5, а не FR-6: одна проблема на документ.
    """
    if is_document_expired(record, check_date):
        return False
    days_left = (record.valid_until - check_date).days
    return days_left <= warn_days
