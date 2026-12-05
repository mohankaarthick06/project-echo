from types import SimpleNamespace

from app.config import Settings
from app.services.adaption_ai import AdaptionService
from app.services.llm import LLMService

SCOPE = {"organization_id": "org_a", "project_id": "proj"}


def test_adaption_llm_service_contract():
    s_none = Settings(_env_file=None)
    llm_none = LLMService(s_none)
    assert llm_none.provider == "adaption"
    assert llm_none.is_remote is False

    s_adapt = Settings(_env_file=None, ADAPTION_API_KEY="pt_live_test_key", ADAPTION_MODEL="gemma-4-26b-a4b-it")
    llm = LLMService(s_adapt)
    assert llm.provider == "adaption"
    assert llm.model == "gemma-4-26b-a4b-it"
    assert llm.is_remote is True


def test_adaption_status_and_augment_qa_endpoints(client):
    status = client.get("/api/v1/adaption/status").json()["data"]
    assert isinstance(status["configured"], bool)

    fake_client = SimpleNamespace(
        models=SimpleNamespace(list=lambda: SimpleNamespace(data=[SimpleNamespace(id="gemma-4-26b-a4b-it")])),
        responses=SimpleNamespace(
            create=lambda **kwargs: SimpleNamespace(
                output_text='{"items": [{"question": "What DB?", "gold_answer": "Qdrant 1.15", "answer_facts": ["Qdrant 1.15"], "source_doc_id": "d1", "question_type": "Basic"}]}'
            )
        ),
    )
    client.post("/api/v1/enterprise/load-demo", params=SCOPE)
    client.app.state.adaption = AdaptionService(
        Settings(_env_file=None, ADAPTION_API_KEY="pt_live_test_key", ADAPTION_MODEL="gemma-4-26b-a4b-it"),
        client.app.state.ingestion.vectors,
        client=fake_client,
    )
    st_res = client.get("/api/v1/adaption/status", params={"probe_models": "true"}).json()["data"]
    assert st_res["configured"] is True
    assert st_res["available_models"] == ["gemma-4-26b-a4b-it"]

    qa_res = client.post("/api/v1/adaption/augment-qa", params={**SCOPE, "count": 1}).json()["data"]
    assert qa_res["generated_count"] == 1
    assert qa_res["items"][0]["gold_answer"] == "Qdrant 1.15"
