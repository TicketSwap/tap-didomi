"""Offline tests for tap-didomi."""

from unittest.mock import Mock

from singer_sdk.helpers._flattening import flatten_schema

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


def test_consent_users_one_partition_per_regulation() -> None:
    """Each configured regulation becomes a partition, keyed with the user id."""
    tap = TapDidomi(config={**CONFIG, "regulations": ["gdpr", "cpra"]})
    stream = next(s for s in tap.discover_streams() if s.name == "consent_users")
    assert stream.partitions == [{"regulation": "gdpr"}, {"regulation": "cpra"}]
    assert stream.primary_keys == ("id", "regulation")
    row = stream.post_process({"id": "u"}, {"regulation": "cpra"})
    assert row
    assert row["regulation"] == "cpra"
    assert stream.emit_activate_version_messages


def test_vendor_choices_survive_flattening() -> None:
    """Targets that flatten nested objects get a column per vendor list."""
    stream = next(
        s
        for s in TapDidomi(config=CONFIG).discover_streams()
        if s.name == "consent_users"
    )
    columns = flatten_schema(stream.schema, max_level=5)["properties"]
    assert {
        "consents__vendors__enabled",
        "consents__vendors__disabled",
        "metadata__country",
    } <= columns.keys()
