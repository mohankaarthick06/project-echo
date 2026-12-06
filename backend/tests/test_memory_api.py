def sample_request():
    return {
        "organization_id": "org_001",
        "chunks": [
            {
                "chunk_id": "chunk_001",
                "document_id": "doc_001",
                "organization_id": "org_001",
                "project_id": "project_001",
                "content": "The team decided to use PostgreSQL because of migration needs.",
                "page_number": 5,
                "source_name": "project_report.pdf",
            }
        ],
    }


def test_extract_and_get_memory(client):
    headers = {"X-Organization-ID": "org_001"}
    response = client.post("/api/v1/memory/extract", json=sample_request(), headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] in {"completed", "partial"}
    assert body["memories_created"] >= 1
    memory = body["memories"][0]
    assert memory["source_document_id"] == "doc_001"
    assert memory["source_chunk_id"] == "chunk_001"

    get_response = client.get(
        f"/api/v1/memory/{memory['memory_id']}",
        headers=headers,
    )
    assert get_response.status_code == 200
    assert get_response.json()["project_id"] == "project_001"


def test_organization_isolation(client):
    headers = {"X-Organization-ID": "org_other"}
    response = client.post("/api/v1/memory/extract", json=sample_request(), headers=headers)
    assert response.status_code == 403


def test_missing_organization_header(client):
    response = client.post("/api/v1/memory/extract", json=sample_request())
    assert response.status_code == 400


def test_repeated_relationship_extraction_preserves_graph(client):
    request = sample_request()
    scope = {"organization_id": "org_graph_retry", "project_id": "project_001"}
    request["organization_id"] = scope["organization_id"]
    request["chunks"][0].update(scope)
    headers = {"X-Organization-ID": scope["organization_id"]}
    assert client.post("/api/v1/memory/extract", json=request, headers=headers).json()["memories_created"]
    def extract():
        result = client.post("/api/v1/relationships/extract", json=scope, headers=headers)
        assert result.status_code == 200
        return result.json()

    first = extract()
    assert first and extract() == first
    assert client.get("/api/v1/graph/relationships", headers=headers).json() == first
