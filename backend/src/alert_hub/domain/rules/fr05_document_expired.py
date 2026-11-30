"""FR-5: документ просрочен — срок истёк к дате проверки (ТЗ 4.1, 4.2, 5.8). Закрывается только вручную."""

from datetime import date

from alert_hub.domain.models.document import DocumentRecord

DOCUMENT_EXPIRED_CODE = "FR-5"


def is_document_expired(record: DocumentRecord, check_date: date) -> bool:
    """True, если документ уже недействителен в день проверки.

    valid_until — последний день действия (DATEND в TMS), поэтому документ со сроком «сегодня» ещё действует:
    он попадает под FR-6 «истекает», а не под FR-5.
    """
    return record.valid_until < check_date
