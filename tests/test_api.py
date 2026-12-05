from sqlalchemy import select

from app.models import Document, IngestionState


SCOPE = {"organization_id": "org_a", "project_id": "proj"}
DOCUMENTS = "/api/v1/documents"


def upload(client, content, filename="report.pptx", **fields):
    return client.post(f"{DOCUMENTS}/upload", data={**SCOPE, **fields}, files={"file": (filename, content)})


def test_health_swagger_and_cors(client, service):
    assert client.get("/health").json() == {"data": {"status": "ok"}}
    assert client.get("/health/ready").json() == {"data": {"status": "ready"}}
    service.vectors.fail_ping = True
    assert client.get("/health/ready").status_code == 503
    assert client.get("/docs").status_code == 200
    assert "/api/v1/documents/upload" in client.get("/openapi.json").json()["paths"]
    preflight = client.options(f"{DOCUMENTS}/upload", headers={
        "Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST",
    })
    assert preflight.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_upload_duplicate_versions_scope_and_deletion(client, service, make_pptx, sessions):
    original = make_pptx("Original document content showing chunk overlap " * 3, "Second slide")
    response = upload(client, original, knowledge_type="technical_report")
    assert response.status_code == 201, response.text
    first = response.json()["data"]
    first_id = first["id"]
    first_url = f"{DOCUMENTS}/{first_id}"
    status = client.get(f"{first_url}/status", params=SCOPE).json()["data"]
    assert status["state"] == "indexed"
    assert status["chunk_count"] == len(service.vectors.published) > 2
    assert status["finished_at"] and status["started_at"]
    assert {chunk.page_number for chunk in service.vectors.published.values()} == {1, 2}
    assert all(chunk.knowledge_type == "technical_report" for chunk in service.vectors.published.values())
    other_scope = {**SCOPE, "organization_id": "org_b"}
    assert client.get(first_url, params=other_scope).status_code == 404
    assert client.get(f"{first_url}/status", params=other_scope).status_code == 404
    assert client.post(f"{first_url}/reindex", params=other_scope).status_code == 404
    assert client.delete(first_url, params=other_scope).status_code == 404

    duplicate = upload(client, original, filename="REPORT.pptx", knowledge_type="technical_report")
    assert duplicate.status_code == 200
    assert duplicate.json()["data"]["id"] == first_id
    assert upload(client, original).status_code == 409
    second = upload(client, make_pptx("Updated document"), knowledge_type="technical_report").json()["data"]
    assert (second["version"], second["prior_version_id"]) == (2, first_id)
    listing = client.get(DOCUMENTS, params={**SCOPE, "limit": 1, "offset": 1}).json()["data"]
    assert [item["id"] for item in listing["items"]] == [first_id]
    assert client.get(DOCUMENTS, params={**SCOPE, "organization_id": "org_b"}).json()["data"]["items"] == []

    assert client.delete(first_url, params=SCOPE).status_code == 204
    assert client.delete(first_url, params=SCOPE).status_code == 204
    assert client.get(first_url, params=SCOPE).status_code == 404
    assert {chunk.document_id for chunk in service.vectors.published.values()} == {second["id"]}
    with sessions() as session:
        stored = session.scalar(select(Document).where(Document.id == first_id))
        assert stored.source_bytes is None
        assert stored.ingestion.state == IngestionState.DELETED
    third = upload(client, original, knowledge_type="technical_report").json()["data"]
    assert (third["version"], third["prior_version_id"]) == (3, second["id"])


def test_failures_reindex_and_retry_delete(client, service, make_pptx):
    service.vectors.fail_stage = True
    failed = upload(client, make_pptx("This document can be reindexed."))
    assert failed.status_code == 503
    document_id = failed.json()["error"]["details"]["document_id"]
    url = f"{DOCUMENTS}/{document_id}"
    assert service.vectors.staged == {}
    status = client.get(f"{url}/status", params=SCOPE).json()["data"]
    assert (status["state"], status["error_code"], status["chunk_count"]) == ("failed", "indexing_failed", 0)

    service.vectors.fail_stage = False
    retried = client.post(f"{url}/reindex", params=SCOPE)
    assert retried.status_code == 200
    assert retried.json()["data"]["ingestion"]["state"] == "indexed"
    point_ids = set(service.vectors.published)
    assert client.post(f"{url}/reindex", params=SCOPE).status_code == 200
    assert set(service.vectors.published) == point_ids

    service.vectors.fail_delete = True
    assert client.delete(url, params=SCOPE).status_code == 503
    assert client.get(f"{url}/status", params=SCOPE).json()["data"]["state"] == "deleting"
    assert client.post(f"{url}/reindex", params=SCOPE).status_code == 409
    service.vectors.fail_delete = False
    assert client.delete(url, params=SCOPE).status_code == 204


def test_api_input_errors(client, service, make_pptx):
    assert upload(client, b"x", "bad.exe").json()["error"]["code"] == "unsupported_document"
    assert upload(client, b"x" * 65537).status_code == 413
    assert upload(client, b"").json()["error"]["code"] == "empty_document"
    malformed = upload(client, b"invalid presentation")
    assert malformed.status_code == 422
    error = malformed.json()["error"]
    assert error["code"] == "malformed_document"
    status = client.get(f"{DOCUMENTS}/{error['details']['document_id']}/status", params=SCOPE)
    assert status.json()["data"]["state"] == "failed"
    assert upload(client, make_pptx("Missing project"), project_id="missing").status_code == 404
    invalid_scope = client.get(DOCUMENTS, params={"organization_id": "org_a"})
    assert invalid_scope.status_code == 422
    assert invalid_scope.json()["error"]["code"] == "validation_error"
    assert client.get(f"{DOCUMENTS}/not-a-uuid", params=SCOPE).status_code == 422
    assert client.get("/unknown").json()["error"]["code"] == "http_error"


def test_reindex_preflight_preserves_published_chunks(client, service, make_pptx):
    document = upload(client, make_pptx("Existing searchable content")).json()["data"]
    url = f"{DOCUMENTS}/{document['id']}"
    original = service.vectors.published.copy()
    service.vectors.fail_collection_check = True
    assert client.post(f"{url}/reindex", params=SCOPE).status_code == 503
    assert service.vectors.published == original
    status = client.get(f"{url}/status", params=SCOPE).json()["data"]
    assert status["state"] == "indexed"
    assert status["error_code"] == "indexing_failed"
    assert status["chunk_count"] == len(original)

    service.vectors.fail_collection_check = False
    assert client.post(f"{url}/reindex", params=SCOPE).status_code == 200
    assert service.vectors.published == original


def test_upload_reindex_preserves_artifact_from_another_pipeline(client, service):
    response = client.post("/api/v1/enterprise/ingest", json={
        **SCOPE, "documents": [{"title": "Team note", "content": "A searchable note."}],
    })
    assert response.status_code == 200, response.text
    items = client.get(DOCUMENTS, params=SCOPE).json()["data"]["items"]
    assert len(items) == 1
    url = f"{DOCUMENTS}/{items[0]['id']}"
    chunks = service.vectors.published.copy()
    assert chunks

    rejected = client.post(f"{url}/reindex", params=SCOPE)
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "reindex_unsupported"
    assert service.vectors.published == chunks
    assert client.get(f"{url}/status", params=SCOPE).json()["data"]["state"] == "indexed"
