"""Сценарий CheckReadiness: готов, только если готовы все зависимости; зависшая зависимость не вешает проверку."""

import asyncio

from alert_hub.application.use_cases.check_readiness import CheckReadiness, InformationalProbe
from helpers.fakes import FakeProbe


async def test_ready_when_all_dependencies_answer() -> None:
    report = await CheckReadiness([FakeProbe("database"), FakeProbe("cache")], timeout_sec=1).execute()
    assert report.ready
    assert [component.healthy for component in report.components] == [True, True]


async def test_not_ready_when_one_dependency_fails() -> None:
    report = await CheckReadiness([FakeProbe("database"), FakeProbe("broker", "fail")], timeout_sec=1).execute()
    assert not report.ready
    assert {component.name: component.healthy for component in report.components} == {
        "database": True,
        "broker": False,
    }


async def test_hanging_dependency_is_reported_after_timeout() -> None:
    probes = [FakeProbe("database"), FakeProbe("broker", "hang")]
    report = await asyncio.wait_for(CheckReadiness(probes, timeout_sec=0.05).execute(), timeout=2)
    assert not report.ready


async def test_lost_pft_heartbeat_is_shown_but_does_not_make_api_unready() -> None:
    # Потеря связи с PFT — повод для FR-7, но реакции на алерты должны приниматься и во время сбоя PFT.
    probes = [FakeProbe("database"), InformationalProbe(FakeProbe("pft_heartbeat", "fail"))]
    report = await CheckReadiness(probes, timeout_sec=1).execute()
    assert report.ready
    assert {component.name: component.healthy for component in report.components} == {
        "database": True,
        "pft_heartbeat": False,
    }
