"""Offline tests for tap-didomi."""

from unittest.mock import Mock

from tap_didomi.tap import TapDidomi, TotalOffsetPaginator

CONFIG = {"api_key": "k", "api_secret": "s", "organization_id": "org"}


def _page(skip: int, n: int) -> Mock:
    return Mock(json=lambda: {"total": 150, "skip": skip, "data": [{}] * n})


def test_discover() -> None:
    """All streams are discovered."""
    streams = TapDidomi(config=CONFIG).discover_streams()
    assert [s.name for s in streams] == ["consent_users", "purposes", "notices"]


def test_offset_paginator_stops_at_total() -> None:
    """Offset pagination continues until `total` is reached or a page is empty."""
    assert TotalOffsetPaginator(0, 100).has_more(_page(0, 100))
    assert not TotalOffsetPaginator(0, 100).has_more(_page(100, 50))
    assert not TotalOffsetPaginator(0, 100).has_more(_page(0, 0))
