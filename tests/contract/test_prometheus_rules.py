"""Правила оповещения Prometheus: сбой доставки виден при любом неуспешном статусе (NFR-8; FR-51)."""

from pathlib import Path
from typing import Any

import pytest
import yaml

from alert_hub.domain.notifications.delivery import DeliveryStatus

ROOT = Path(__file__).resolve().parents[2]
RULES = ROOT / "infra" / "prometheus" / "alert-rules.yml"


def _rules() -> list[dict[str, Any]]:
    loaded = yaml.safe_load(RULES.read_text(encoding="utf-8"))
    return [rule for group in loaded["groups"] for rule in group["rules"]]


@pytest.mark.parametrize("status", [DeliveryStatus.TEMPORARY_FAILURE, DeliveryStatus.PERMANENT_FAILURE])
def test_every_failed_delivery_status_has_alert(status: DeliveryStatus) -> None:
    selector = f'alerthub_deliveries_last_hour{{status="{status.value}"}}'
    assert [rule["alert"] for rule in _rules() if selector in rule["expr"]]


def test_every_rule_points_to_existing_runbook() -> None:
    for rule in _rules():
        assert (ROOT / rule["annotations"]["runbook"]).is_file(), rule["alert"]
