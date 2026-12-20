"""Tests for the bounded async IpswichClient (retries, errors, aggregation)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp import ClientResponseError, RequestInfo
from yarl import URL

from custom_components.ipswich.client import IpswichApiError, IpswichClient
from tests.conftest import IPSWICH_LAT, IPSWICH_LON


def _make_response(
    *,
    status: int = 200,
    json_data=None,
    text_data: str = "",
):
    resp = MagicMock()
    resp.status = status
    if status >= 400:
        req_info = RequestInfo(
            url=URL("https://example.invalid/feed"),
            method="GET",
            headers={},
            real_url=URL("https://example.invalid/feed"),
        )
        resp.raise_for_status.side_effect = ClientResponseError(
            req_info, (), status=status, message=f"HTTP {status}"
        )
    else:
        resp.raise_for_status.return_value = None
    resp.json = AsyncMock(return_value=json_data)
    resp.text = AsyncMock(return_value=text_data)
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=resp)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


async def test_client_retries_transient_503_and_succeeds() -> None:
    session = MagicMock()
    session.get.side_effect = [
        _make_response(status=503),
        _make_response(status=200, json_data={"data": []}),
    ]
    client = IpswichClient(session, max_retries=2, retry_backoff_seconds=0.0)
    assert await client.fetch_bulletins() == []
    assert session.get.call_count == 2


async def test_client_does_not_retry_404() -> None:
    session = MagicMock()
    session.get.return_value = _make_response(status=404)
    client = IpswichClient(session, max_retries=2, retry_backoff_seconds=0.0)
    with pytest.raises(IpswichApiError, match="404"):
        await client.fetch_bulletins()
    assert session.get.call_count == 1


async def test_client_retries_timeout_then_raises() -> None:
    session = MagicMock()
    session.get.side_effect = TimeoutError("timed out")
    client = IpswichClient(session, max_retries=2, retry_backoff_seconds=0.0)
    with pytest.raises(IpswichApiError, match="timed out"):
        await client.fetch_bulletins()
    assert session.get.call_count == 3


async def test_fetch_road_incidents_aggregates_and_survives_partial_failure(
    ims_road_double_encoded,
    tmr_road_double_encoded,
) -> None:
    session = MagicMock()
    session.get.side_effect = [
        _make_response(json_data=ims_road_double_encoded),
        _make_response(json_data=tmr_road_double_encoded),
        _make_response(status=500),
        _make_response(status=500),
        _make_response(status=500),
    ]
    client = IpswichClient(session, max_retries=0, retry_backoff_seconds=0.0)
    items = await client.fetch_road_incidents(IPSWICH_LAT, IPSWICH_LON, 5.0)
    assert {(item.source, item.incident_id) for item in items} == {
        ("ims_road", "IMS-100"),
        ("tmr_road", "900001"),
    }


async def test_fetch_road_incidents_raises_when_all_fail() -> None:
    session = MagicMock()
    session.get.return_value = _make_response(status=502)
    client = IpswichClient(session, max_retries=0, retry_backoff_seconds=0.0)
    with pytest.raises(IpswichApiError, match="All road incident sources failed"):
        await client.fetch_road_incidents(IPSWICH_LAT, IPSWICH_LON, 5.0)


async def test_fetch_fire_danger_rating_falls_back_to_v1(
    fire_danger_v1_payload,
) -> None:
    session = MagicMock()
    session.get.side_effect = [
        _make_response(status=503),
        _make_response(json_data=fire_danger_v1_payload),
    ]
    client = IpswichClient(session, max_retries=0, retry_backoff_seconds=0.0)
    fdr = await client.fetch_fire_danger_rating()
    assert fdr is not None
    assert fdr.rating == "Moderate"
    assert fdr.toban == "No"


async def test_fetch_fire_danger_rating_raises_when_both_fail() -> None:
    session = MagicMock()
    session.get.return_value = _make_response(status=500)
    client = IpswichClient(session, max_retries=0, retry_backoff_seconds=0.0)
    with pytest.raises(IpswichApiError, match="Fire danger rating fetch failed"):
        await client.fetch_fire_danger_rating()


async def test_fetch_public_holidays_partial_year_failure() -> None:
    session = MagicMock()
    session.get.side_effect = [
        _make_response(
            json_data=[
                {"date": "2026-01-26", "localName": "Australia Day", "global": True}
            ]
        ),
        _make_response(status=503),
    ]
    client = IpswichClient(session, max_retries=0, retry_backoff_seconds=0.0)
    events = await client.fetch_public_holidays(year=2026)
    assert [ev.name for ev in events] == ["Australia Day"]


async def test_fetch_public_holidays_all_fail() -> None:
    session = MagicMock()
    session.get.return_value = _make_response(status=503)
    client = IpswichClient(session, max_retries=0, retry_backoff_seconds=0.0)
    with pytest.raises(IpswichApiError, match="Public holiday fetch failed"):
        await client.fetch_public_holidays(year=2026)


async def test_xml_parse_errors_wrapped_in_api_error() -> None:
    session = MagicMock()
    session.get.return_value = _make_response(text_data="<broken")
    client = IpswichClient(session, max_retries=0, retry_backoff_seconds=0.0)
    with pytest.raises(IpswichApiError, match="Invalid BoM warnings XML"):
        await client.fetch_weather_warnings()
    with pytest.raises(IpswichApiError, match="Invalid air quality XML"):
        await client.fetch_air_quality(IPSWICH_LAT, IPSWICH_LON)


async def test_xml_dtd_wrapped_in_api_error() -> None:
    session = MagicMock()
    session.get.return_value = _make_response(text_data="<!DOCTYPE x><rss/>")
    client = IpswichClient(session, max_retries=0, retry_backoff_seconds=0.0)
    with pytest.raises(IpswichApiError, match="DTD"):
        await client.fetch_weather_warnings()
