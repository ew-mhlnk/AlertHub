"""Маскирование секретов и контактов в логах (AGENTS 9.4) и trace_id в каждой записи (NFR-7, AGENTS 9.5)."""

from alert_hub.adapters.observability.logging import MASK, add_trace_id, mask_sensitive_fields
from alert_hub.adapters.observability.trace import bind_trace_id


def test_sensitive_fields_are_masked() -> None:
    event = {
        "event": "request",
        "Authorization": "Bearer abc",
        "api_key": "k-1",
        "webhook_secret": "s",
        "driver_phone": "+375291112233",
        "email": "driver@example.com",
        "unit_id": "PFT-1001",
    }
    masked = mask_sensitive_fields(None, "info", dict(event))
    assert masked["Authorization"] == MASK
    assert masked["api_key"] == MASK
    assert masked["webhook_secret"] == MASK
    assert masked["driver_phone"] == MASK
    assert masked["email"] == MASK
    assert masked["unit_id"] == "PFT-1001"


def test_trace_id_is_added_to_log_records() -> None:
    bind_trace_id("trace-42")
    assert add_trace_id(None, "info", {"event": "x"})["trace_id"] == "trace-42"
