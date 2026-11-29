import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest
import redis.asyncio as redis
from httpx import AsyncClient
from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from feedstream.models import Event
from feedstream.redis_client import RedisClient
from feedstream.settings import settings
from feedstream.worker import parse_ais_message, write_event


@pytest.mark.asyncio
async def test_cache_hit_on_second_request(
    client: AsyncClient, db_session: AsyncSession, mock_redis_client
):
    """Test that second request hits cache."""
    # Insert test data
    await db_session.execute(
        insert(Event).values(
            id=uuid.uuid4(),
            source="aisstream",
            event_type="PositionReport",
            payload={"test": True},
            dedup_key="mmsi:123",
        )
    )
    await db_session.commit()

    # First request - should miss cache and hit DB
    response1 = await client.get("/events?limit=10")
    assert response1.status_code == 200
    data1 = response1.json()

    # Second request - should hit cache
    response2 = await client.get("/events?limit=10")
    assert response2.status_code == 200
    data2 = response2.json()

    # Responses should be identical
    assert data1 == data2

    # Check that cache was used
    assert len(mock_redis_client._cache) > 0
    cache_key = list(mock_redis_client._cache.keys())[0]
    assert cache_key.startswith("events:")


@pytest.mark.asyncio
async def test_cache_invalidation_on_new_event(
    client: AsyncClient, db_session: AsyncSession, mock_redis_client
):
    """Test that cache is invalidated when new events are written."""
    # Insert initial data
    await db_session.execute(
        insert(Event).values(
            id=uuid.uuid4(),
            source="aisstream",
            event_type="PositionReport",
            payload={"test": True},
            dedup_key="mmsi:123",
        )
    )
    await db_session.commit()

    # First request - populates cache
    response1 = await client.get("/events?limit=10")
    assert response1.status_code == 200
    initial_count = response1.json()["total_count"]

    # Verify cache is populated
    assert len(mock_redis_client._cache) > 0

    # Insert a new event through the real worker write path (which calls
    # delete_pattern("events:*") on success) — not by calling the mock directly.
    event_dict = parse_ais_message(
        json.dumps(
            {
                "MessageType": "PositionReport",
                "MetaData": {"MMSI": 999, "time_utc": "2024-01-02 00:00:00"},
                "Message": {},
            }
        )
    )
    assert event_dict is not None
    assert await write_event(db_session, event_dict) == "inserted"

    # Cache should be cleared by the write
    assert len(mock_redis_client._cache) == 0

    # Second request - should get updated data
    response2 = await client.get("/events?limit=10")
    assert response2.status_code == 200
    updated_count = response2.json()["total_count"]

    # Count should have increased
    assert updated_count == initial_count + 1


@pytest.mark.asyncio
async def test_cache_key_differentiation(
    client: AsyncClient, db_session: AsyncSession, mock_redis_client
):
    """Test that different query parameters generate different cache keys."""
    # Insert test data
    for i in range(5):
        await db_session.execute(
            insert(Event).values(
                id=uuid.uuid4(),
                source=f"source_{i % 2}",  # Alternate between source_0 and source_1
                event_type="PositionReport",
                payload={"seq": i},
                dedup_key=f"mmsi:{i}",
            )
        )
    await db_session.commit()

    # Make requests with different filters
    response_all = await client.get("/events?limit=10")
    response_source0 = await client.get("/events?source=source_0&limit=10")
    response_source1 = await client.get("/events?source=source_1&limit=10")

    assert response_all.status_code == 200
    assert response_source0.status_code == 200
    assert response_source1.status_code == 200

    # Should have different cache entries
    assert len(mock_redis_client._cache) >= 3

    # Verify different results
    all_events = response_all.json()["events"]
    source0_events = response_source0.json()["events"]
    source1_events = response_source1.json()["events"]

    assert len(all_events) == 5
    assert len(source0_events) == 3  # source_0: indices 0, 2, 4
    assert len(source1_events) == 2  # source_1: indices 1, 3


@pytest.mark.asyncio
async def test_cache_ttl_expiration(
    client: AsyncClient, db_session: AsyncSession, mock_redis_client
):
    """Test cache TTL functionality (mock implementation)."""
    # Insert test data
    await db_session.execute(
        insert(Event).values(
            id=uuid.uuid4(),
            source="aisstream",
            event_type="PositionReport",
            payload={"test": True},
            dedup_key="mmsi:123",
        )
    )
    await db_session.commit()

    # Make request to populate cache
    response = await client.get("/events?limit=10")
    assert response.status_code == 200

    # Verify cache is populated
    assert len(mock_redis_client._cache) > 0

    # Every cached /events entry must carry the real 5-minute TTL.
    assert mock_redis_client._ttls
    assert all(ttl == 300 for ttl in mock_redis_client._ttls.values())


@pytest.mark.asyncio
async def test_cache_with_pagination(
    client: AsyncClient, db_session: AsyncSession, mock_redis_client
):
    """Test that paginated requests are cached separately."""
    # Insert test data with different timestamps
    base_time = datetime.now(UTC).replace(tzinfo=None)
    for i in range(5):
        await db_session.execute(
            insert(Event).values(
                id=uuid.uuid4(),
                source="aisstream",
                event_type="PositionReport",
                payload={"seq": i},
                dedup_key=f"mmsi:{i}",
                received_at=base_time - timedelta(minutes=i),
            )
        )
    await db_session.commit()

    # Make paginated requests
    response_page1 = await client.get("/events?limit=2")
    assert response_page1.status_code == 200

    # Get cursor for next page
    next_cursor = response_page1.json()["next_cursor"]
    assert next_cursor is not None

    # Make second page request
    response_page2 = await client.get(f"/events?limit=2&cursor={next_cursor}")
    assert response_page2.status_code == 200

    # Should have separate cache entries for each page
    assert len(mock_redis_client._cache) >= 2

    # Verify different content
    page1_events = response_page1.json()["events"]
    page2_events = response_page2.json()["events"]

    assert len(page1_events) == 2
    assert len(page2_events) == 2
    assert page1_events != page2_events  # Different pages should have different content


class _ScanOnlyRedis:
    """Fake Redis that only implements the SCAN-based deletion surface.

    If delete_pattern regresses to KEYS, this object raises AttributeError.
    """

    def __init__(self, keys):
        self.keys = list(keys)

    async def scan_iter(self, match=None, count=None):
        prefix = (match or "").rstrip("*")
        for key in list(self.keys):
            if key.startswith(prefix):
                yield key

    async def delete(self, key):
        if key not in self.keys:
            return 0
        self.keys.remove(key)
        return 1


@pytest.mark.asyncio
async def test_delete_pattern_scans_and_deletes_matches():
    fake = _ScanOnlyRedis(["events:a", "events:b", "other:c"])
    redis_client = RedisClient(settings)
    redis_client._client = fake

    deleted = await redis_client.delete_pattern("events:*")

    assert deleted == 2
    assert fake.keys == ["other:c"]


class _FailingRedis:
    """Fake Redis whose every operation raises, like an unreachable server."""

    def __init__(self):
        self.calls = 0

    async def scan_iter(self, match=None, count=None):
        self.calls += 1
        raise redis.RedisError("connection refused")
        yield  # pragma: no cover - keeps this an async generator


@pytest.mark.asyncio
async def test_redis_failure_opens_cooldown():
    """A cache outage must not be paid on every request/insert."""
    fake = _FailingRedis()
    client = RedisClient(settings)
    client._client = fake

    assert await client.delete_pattern("events:*") == 0
    assert fake.calls == 1
    assert client._is_unavailable()

    # During the cooldown the client short-circuits instead of timing out again.
    assert await client.delete_pattern("events:*") == 0
    assert await client.get("events:x") is None
    assert await client.set("events:x", {"a": 1}) is False
    assert fake.calls == 1
