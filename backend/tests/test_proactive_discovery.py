import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from unittest.mock import Mock

import pytest

from app.discovery.events import MAX_ACTIVITY_LENGTH, ActivityEvent, NotificationStorageUnavailable, ProactiveConfig, ProactiveDiscovery
from app.discovery.notifications import InMemoryNotificationStore
from app.discovery.providers import EvidenceExplanation, FixtureAuthorization, KeywordIssueUnderstanding
from app.discovery.schemas import AccessContext, Scope
from app.discovery.service import DiscoveryAccessDenied, DiscoveryService, DiscoveryUnavailable
from test_discovery import ACCESS, ATLAS, ATLAS_RECORD, ATLAS_SOURCE, ISSUE, ORION, RESTRICTED, RecordingRetrieval, fixture_service


EVENT = ActivityEvent(
    event_id="orion-incident-417",
    event_type="issue_submitted",
    scope=ORION,
    content=ISSUE.text,
    occurred_at=datetime(2026, 12, 5, 11, 30, tzinfo=UTC),
)
COLLEAGUE = AccessContext(principal_id="other-engineer")
FOREIGN_ORION = Scope(organization_id="other_labs", project_id=ORION.project_id)
FOREIGN = AccessContext(principal_id="external-engineer")
SECOND_RECORD = ATLAS_RECORD.model_copy(update={
    "historical_issue": "PostgreSQL schema migration locks delayed checkout during deployment and rollback.",
    "documented_solution": "Build the new index concurrently before rollout.",
    "citations": (ATLAS_SOURCE.model_copy(update={"document_id": "atlas-index-playbook", "chunk_id": "index-3"}),),
})


def _handler(*, candidates=(ATLAS_RECORD,), store=None, config=None, **providers):
    return ProactiveDiscovery(
        fixture_service(candidates, **providers),
        InMemoryNotificationStore() if store is None else store,
        config=ProactiveConfig() if config is None else config,
    )


def test_issue_automatically_surfaces_atlas_solution_with_citation_and_safe_replay():
    authorization = FixtureAuthorization({
        ACCESS.principal_id: frozenset({ORION, ATLAS}), COLLEAGUE.principal_id: frozenset({ORION, ATLAS}),
    })
    handler = _handler(authorization=authorization)
    result = handler.process(EVENT.model_dump(mode="json"), ACCESS)
    replay = handler.process(EVENT, ACCESS)
    (notice,) = handler.list_notifications(ORION, ACCESS)
    colleague_can_see = bool(handler.list_notifications(ORION, COLLEAGUE))

    assert result.status == "processed" and result.created_ids == (notice.id,)
    assert replay.status == "processed" and replay.created_ids == () and replay.duplicate_count == 1
    assert notice.event_id == EVENT.event_id
    assert notice.scope == ORION and notice.recipient_id == ACCESS.principal_id and not notice.read
    assert notice.citations == (ATLAS_SOURCE,)
    assert notice.documented_solution == ATLAS_RECORD.documented_solution
    assert "may be relevant" in notice.explanation
    assert not colleague_can_see
    print(json.dumps({
        "fixture_backed": True,
        "event": EVENT.model_dump(mode="json"),
        "first_processing": result.model_dump(mode="json"),
        "replay": replay.model_dump(mode="json"),
        "notification": notice.model_dump(mode="json"),
        "other_recipient_can_see": colleague_can_see,
    }, indent=2))


@pytest.mark.parametrize("event_type", ["project_update_recorded", "discussion_recorded"])
def test_other_supported_activities_trigger_discovery(event_type):
    assert _handler().process(EVENT.model_copy(update={"event_type": event_type}), ACCESS).created_ids


def test_same_evidence_can_help_a_new_event():
    handler = _handler()
    first = handler.process(EVENT, ACCESS)
    second = handler.process(EVENT.model_copy(update={"event_id": "orion-incident-418"}), ACCESS)
    assert first.created_ids and second.created_ids and first.created_ids != second.created_ids
    assert len(handler.list_notifications(ORION, ACCESS)) == 2


@pytest.mark.parametrize("event_updates,status", [
    ({"event_type": "document_viewed"}, "unsupported_event"),
    ({"content": " \t \n"}, "insufficient_content"),
    ({"content": "PostgreSQL"}, "insufficient_content"),
    ({"content": "x" * (MAX_ACTIVITY_LENGTH + 1)}, "invalid_event"),
    ({"content": 12}, "invalid_event"),
    ({"event_id": " ", "occurred_at": "yesterday"}, "invalid_event"),
    ({"recipient_id": "other-engineer", "grants": ["atlas"]}, "invalid_event"),
])
def test_invalid_or_unsupported_activity_does_not_invoke_discovery(event_updates, status):
    handler = _handler()
    handler.discovery.discover = Mock(wraps=handler.discovery.discover)
    assert handler.process(EVENT.model_dump() | event_updates, ACCESS).status == status
    handler.discovery.discover.assert_not_called()
    assert handler.list_notifications(ORION, ACCESS) == ()


def test_no_match_and_below_notification_threshold_are_distinct():
    unrelated = EVENT.model_copy(update={"content": "Broken badge printer prevents temporary visitor check-in."})
    handler = _handler(config=ProactiveConfig(min_relevance=0.99))
    assert handler.process(unrelated, ACCESS).status == "no_match"
    assert handler.process(EVENT, ACCESS).status == "not_eligible"
    assert handler.list_notifications(ORION, ACCESS) == ()


def test_unauthorized_activity_and_raw_context_do_not_invoke_discovery():
    handler = _handler()
    handler.discovery.discover = Mock(wraps=handler.discovery.discover)
    assert handler.process(EVENT, COLLEAGUE).status == "unauthorized"
    assert handler.process(EVENT, {"principal_id": ACCESS.principal_id}).status == "unauthorized"
    handler.discovery.discover.assert_not_called()


def test_ungranted_project_and_cross_org_evidence_do_not_generate_notifications():
    foreign_atlas = Scope(organization_id="other_labs", project_id=ATLAS.project_id)
    foreign_record = ATLAS_RECORD.model_copy(update={
        "scope": foreign_atlas, "citations": (ATLAS_SOURCE.model_copy(update={"scope": foreign_atlas}),),
    })
    restricted = ATLAS_RECORD.model_copy(update={
        "scope": RESTRICTED, "citations": (ATLAS_SOURCE.model_copy(update={"scope": RESTRICTED}),),
    })
    misplaced_citation = ATLAS_RECORD.model_copy(update={"citations": foreign_record.citations})
    authorization = FixtureAuthorization({ACCESS.principal_id: frozenset({ORION, ATLAS, foreign_atlas})})
    handler = _handler(retrieval=RecordingRetrieval((foreign_record, restricted, misplaced_citation)), authorization=authorization)

    assert handler.process(EVENT, ACCESS).status == "no_match"
    assert handler.list_notifications(ORION, ACCESS) == ()


def test_recipient_and_organization_isolation_and_read_status():
    handler = _handler(authorization=FixtureAuthorization({
        ACCESS.principal_id: frozenset({ORION, ATLAS}), COLLEAGUE.principal_id: frozenset({ORION, ATLAS}),
        FOREIGN.principal_id: frozenset({FOREIGN_ORION}),
    }))
    (identifier,) = handler.process(EVENT, ACCESS).created_ids
    assert handler.mark_read(ORION, COLLEAGUE, identifier) is None
    assert handler.mark_read(FOREIGN_ORION, FOREIGN, identifier) is None
    assert handler.list_notifications(FOREIGN_ORION, FOREIGN) == ()
    with pytest.raises(DiscoveryAccessDenied):
        handler.list_notifications(ORION, FOREIGN)
    assert not handler.list_notifications(ORION, ACCESS)[0].read
    assert handler.mark_read(ORION, ACCESS, identifier).read
    assert handler.mark_read(ORION, ACCESS, identifier).read
    assert handler.list_notifications(ORION, ACCESS)[0].read


def test_revoked_evidence_access_blocks_read_and_status_updates():
    authorization = FixtureAuthorization({ACCESS.principal_id: frozenset({ORION, ATLAS})})
    handler = _handler(authorization=authorization)
    (identifier,) = handler.process(EVENT, ACCESS).created_ids
    authorization.grants[ACCESS.principal_id] = frozenset({ORION})
    assert handler.list_notifications(ORION, ACCESS) == ()
    assert handler.mark_read(ORION, ACCESS, identifier) is None
    authorization.grants[ACCESS.principal_id] = frozenset({ORION, ATLAS})
    assert not handler.list_notifications(ORION, ACCESS)[0].read
    authorization.grants[ACCESS.principal_id] = frozenset({ATLAS})
    with pytest.raises(DiscoveryAccessDenied):
        handler.mark_read(ORION, ACCESS, identifier)


def test_evidence_access_is_checked_again_when_permissions_change_during_discovery():
    authorization = FixtureAuthorization({ACCESS.principal_id: frozenset({ORION, ATLAS})})

    class RevokingExplanation(EvidenceExplanation):
        def explain(self, candidate, shared_terms):
            authorization.grants[ACCESS.principal_id] = frozenset({ORION})
            return super().explain(candidate, shared_terms)

    handler = _handler(authorization=authorization, explanation=RevokingExplanation())
    assert handler.process(EVENT, ACCESS).status == "not_eligible"
    assert handler.store.list_for_recipient(ORION, ACCESS.principal_id) == ()


@pytest.mark.parametrize("name,method,error_code", [
    ("retrieval", "retrieve", "discovery_unavailable"),
    ("authorization", "allowed_scopes", "authorization_unavailable"),
])
def test_provider_error_is_retryable_and_returns_no_sensitive_details(name, method, error_code):
    failed = Mock()
    getattr(failed, method).side_effect = TimeoutError("private input and credentials")
    handler = _handler(**{name: failed})
    result = handler.process(EVENT, ACCESS)
    assert result.status == "retryable_failure" and result.error_code == error_code and result.created_ids == ()
    assert "private" not in result.model_dump_json()
    assert handler.store.list_for_recipient(ORION, ACCESS.principal_id) == ()
    if name == "authorization":
        with pytest.raises(DiscoveryUnavailable):
            handler.list_notifications(ORION, ACCESS)


def test_notification_storage_failure_is_distinct_from_no_match():
    store = Mock(spec=InMemoryNotificationStore)
    store.insert.side_effect = OSError("backend storage failure")
    store.list_for_recipient.side_effect = OSError("backend storage failure")
    handler = _handler(store=store)
    result = handler.process(EVENT, ACCESS)
    assert result.status == "retryable_failure" and result.error_code == "notification_storage_unavailable"
    assert result.created_ids == ()
    with pytest.raises(NotificationStorageUnavailable, match="Could not list"):
        handler.list_notifications(ORION, ACCESS)


@pytest.mark.parametrize("commit_before_error", [False, True])
def test_partial_storage_failure_retry_keeps_valid_notifications(commit_before_error):
    store = InMemoryNotificationStore()
    insert = store.insert
    attempts = 0

    def fail_second(notification, *, event_limit):
        nonlocal attempts
        attempts += 1
        if attempts == 2:
            if commit_before_error:
                insert(notification, event_limit=event_limit)
            raise TimeoutError("lost storage acknowledgment")
        return insert(notification, event_limit=event_limit)

    store.insert = fail_second
    handler = _handler(candidates=(ATLAS_RECORD, SECOND_RECORD), store=store)
    first = handler.process(EVENT, ACCESS)
    assert first.status == "retryable_failure" and len(first.created_ids) == 1
    retry = handler.process(EVENT, ACCESS)
    assert retry.status == "processed"
    assert len(retry.created_ids) == (0 if commit_before_error else 1)
    assert retry.duplicate_count == (2 if commit_before_error else 1)
    assert len(handler.list_notifications(ORION, ACCESS)) == 2
    assert handler.process(EVENT, ACCESS).duplicate_count == 2


def test_event_quota_persists_across_retries_with_changed_retrieval():
    retrieval = RecordingRetrieval((ATLAS_RECORD,))
    handler = _handler(retrieval=retrieval, config=ProactiveConfig(max_notifications=1))
    assert len(handler.process(EVENT, ACCESS).created_ids) == 1
    retrieval.candidates = (SECOND_RECORD,)
    replay = handler.process(EVENT, ACCESS)
    assert replay.limit_reached and replay.created_ids == ()
    assert len(handler.list_notifications(ORION, ACCESS)) == 1


def test_shared_fixture_store_concurrent_replays_insert_once():
    handler = _handler()
    with ThreadPoolExecutor(max_workers=4) as executor:
        outcomes = tuple(executor.map(lambda _: handler.process(EVENT, ACCESS), range(8)))
    assert sum(len(result.created_ids) for result in outcomes) == 1
    assert sum(result.duplicate_count for result in outcomes) == 7
    assert len(handler.list_notifications(ORION, ACCESS)) == 1


def test_real_mode_rejects_fixture_notification_storage():
    discovery = DiscoveryService(
        mode="real", retrieval=Mock(), authorization=Mock(),
        understanding=KeywordIssueUnderstanding(), explanation=EvidenceExplanation(),
    )
    with pytest.raises(NotificationStorageUnavailable, match="non-fixture"):
        ProactiveDiscovery(discovery, InMemoryNotificationStore())
