from concurrent.futures import ThreadPoolExecutor
from math import ceil
from os import environ
from statistics import median
from time import perf_counter_ns
from uuid import uuid4

import pytest
from sqlalchemy import MetaData, create_engine, create_mock_engine
from sqlalchemy.dialects.postgresql import dialect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema, CreateTable, DropSchema

from app.discovery.notifications import InsertOutcome, Notification
from app.discovery.postgres_notifications import PostgresNotificationStore
from app.discovery.integration import SourceKey
from test_backend_integration import ACTOR, ATLAS, HEADERS, ISSUE as API_ISSUE, PREFIX, SCOPE, _api_harness, adapter_environment
from test_discovery import ACCESS, ORION, fixture_service, ATLAS_RECORD, ISSUE


def _notice(event_id: str, chunk: str | None = None) -> Notification:
    record = ATLAS_RECORD
    if chunk is not None:
        record = record.model_copy(update={"citations": (record.citations[0].model_copy(update={"chunk_id": chunk}),)})
    (recommendation,) = fixture_service((record,)).discover(ISSUE, ACCESS).recommendations
    return Notification.from_recommendation(event_id=event_id, scope=ORION, recipient_id=ACCESS.principal_id,
                                            recommendation=recommendation)


def test_postgres_ddl_uses_source_scoped_uniqueness_and_requires_postgresql():
    engine = create_engine("sqlite://")
    try:
        with pytest.raises(ValueError, match="require PostgreSQL"):
            PostgresNotificationStore(sessionmaker(engine), MetaData())
    finally:
        engine.dispose()
    metadata = MetaData()
    mock = create_mock_engine("postgresql://", lambda *_: None)
    store = PostgresNotificationStore(sessionmaker(mock), metadata)
    ddl = str(CreateTable(store.claims).compile(dialect=dialect()))
    assert "PRIMARY KEY (organization_id, project_id, recipient_id, event_id, source_organization, source_project, document_id, chunk_id)" in ddl
    assert "FOREIGN KEY(notification_id) REFERENCES discovery_notifications (id) ON DELETE CASCADE" in ddl
    assert "JSONB" in str(CreateTable(store.notices).compile(dialect=dialect()))


@pytest.fixture
def postgres_engine():
    url = environ.get("ECHO_TEST_DATABASE_URL")
    if not url:
        pytest.skip("ECHO_TEST_DATABASE_URL is unset. A disposable PostgreSQL database is required.")
    engine = create_engine(url, hide_parameters=True)
    if engine.dialect.name != "postgresql":
        engine.dispose()
        pytest.fail("ECHO_TEST_DATABASE_URL must point to disposable PostgreSQL.")
    schema = f"echo_discovery_test_{uuid4().hex}"
    with engine.begin() as connection:
        connection.execute(CreateSchema(schema))
    scoped_engine = engine.execution_options(schema_translate_map={None: schema})
    try:
        yield scoped_engine
    finally:
        with engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
        engine.dispose()


def test_postgres_restart_replay_and_cross_session_concurrent_quota(postgres_engine):
    metadata = MetaData()
    store = PostgresNotificationStore(sessionmaker(postgres_engine), metadata)
    metadata.create_all(postgres_engine)
    notice = _notice("event-1")
    with ThreadPoolExecutor(max_workers=4) as executor:
        writes = list(executor.map(lambda _: store.insert(notice, event_limit=2), range(8)))
    assert writes.count(InsertOutcome.CREATED) == 1 and writes.count(InsertOutcome.DUPLICATE) == 7

    restarted = PostgresNotificationStore(sessionmaker(postgres_engine), MetaData())
    assert restarted.get_for_recipient(ORION, ACCESS.principal_id, notice.id) == notice
    assert restarted.insert(notice, event_limit=2) == InsertOutcome.DUPLICATE
    distinct = [_notice("event-1", f"distinct-{index}") for index in range(5)]
    with ThreadPoolExecutor(max_workers=4) as executor:
        writes = list(executor.map(lambda item: restarted.insert(item, event_limit=2), distinct))
    assert writes.count(InsertOutcome.CREATED) == 1 and writes.count(InsertOutcome.EVENT_LIMIT) == 4
    assert restarted.insert(_notice("event-2"), event_limit=2) == InsertOutcome.CREATED
    assert len(restarted.list_for_recipient(ORION, ACCESS.principal_id)) == 3
    assert restarted.mark_read(ORION, "unrelated", notice.id) is None
    assert restarted.mark_read(ORION, ACCESS.principal_id, notice.id).read
    assert store.get_for_recipient(ORION, ACCESS.principal_id, notice.id).read


def test_authenticated_adapter_flow_uses_postgres_sources_and_notifications(postgres_engine):
    with adapter_environment(postgres_engine) as env:
        metadata = MetaData()
        store = PostgresNotificationStore(env.sessions, metadata)
        metadata.create_all(postgres_engine)
        client, replay = _api_harness(env, store)

        def submit(event_id):
            response = client.post("/test-host/issues", headers=HEADERS, json={"event_id": event_id, "text": API_ISSUE.text})
            assert response.status_code == 201
            (identifier,) = response.json()["discovery"]["created_ids"]
            return identifier

        start = perf_counter_ns()
        identifier = submit("postgres-orion-417")
        first_request_ms = (perf_counter_ns() - start) / 1_000_000
        assert replay("postgres-orion-417", ACTOR).duplicate_count == 1
        restarted = PostgresNotificationStore(env.sessions, MetaData())
        client, _ = _api_harness(env, restarted)
        path = f"{PREFIX}/notifications/{identifier}"
        notice = client.get(path, headers=HEADERS, params=SCOPE).json()["data"]
        assert notice["citations"][0]["page_number"] == 5
        assert notice["citations"][0]["document_id"] == "atlas-17"
        assert notice["kind"] == "documented_solution"
        assert client.get(path, headers={"Authorization": "Bearer test-colleague"}, params=SCOPE).status_code == 404
        assert client.patch(f"{path}/read", headers=HEADERS, params=SCOPE).json()["data"]["read"] is True

        key = SourceKey(ATLAS, "atlas-17", "atlas-17:chunk")
        times = {"canonical_postgres": [], "post_commit_http": [], "postgres_insert": []}
        for index in range(30):
            start = perf_counter_ns()
            assert key in env.sources.resolve(ACTOR, (key,))
            times["canonical_postgres"].append((perf_counter_ns() - start) / 1_000_000)
            start = perf_counter_ns()
            submit(f"postgres-timing-{index}")
            times["post_commit_http"].append((perf_counter_ns() - start) / 1_000_000)
            item = _notice(f"persistence-timing-{index}")
            start = perf_counter_ns()
            assert store.insert(item, event_limit=2) is InsertOutcome.CREATED
            times["postgres_insert"].append((perf_counter_ns() - start) / 1_000_000)

        print(f"PostgreSQL adapter demonstration: {identifier}, citation atlas-17 page 5, first request {first_request_ms:.3f} ms")
        for name, samples in times.items():
            p95 = sorted(samples)[ceil(0.95 * len(samples)) - 1]
            print(f"{name}: n={len(samples)}, median={median(samples):.3f} ms, p95={p95:.3f} ms")
