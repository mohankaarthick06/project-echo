from app.evaluation.metrics import compute_retrieval_metrics, fact_completeness, rouge_1_f1, rouge_l_f1

SCOPE = {"organization_id": "org_a", "project_id": "proj"}


def test_eval_metrics_unit():
    rm = compute_retrieval_metrics(["d2", "d1", "d3"], ["d1", "d3"])
    assert rm["recall_at_1"] == 0.0
    assert rm["recall_at_5"] == 1.0
    assert rm["mrr"] == 0.5
    assert 0.0 < rm["ndcg_at_10"] <= 1.0

    assert rouge_1_f1("Qdrant 1.15 uses 384 dimensions", "Qdrant 1.15 uses 384 dimensions") == 1.0
    assert rouge_l_f1("the cat sat on mat", "cat sat on the mat") > 0.8
    assert fact_completeness(
        "We migrated to Qdrant 1.15 with 384-dimensional embeddings.",
        ["Qdrant 1.15", "384-dimensional"],
    ) == 1.0


def test_eval_run_endpoint_enterprise_demo(client, tmp_path):
    # Point evaluator data/reports to isolated tmp_path for clean test
    from types import SimpleNamespace
    from app.config import Settings
    from app.llm.adaption_client import AdaptionClientWrapper
    from app.llm.service import LLMService as CentralizedLLMService

    fake_sdk = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=lambda **_: SimpleNamespace(
                    choices=[
                        SimpleNamespace(
                            message=SimpleNamespace(
                                content="Based on retrieved records [1]: November 14, 2026 cutover, 384-dim all-MiniLM-L6-v2, Qdrant 1.15, PgBouncer pooling."
                            )
                        )
                    ]
                )
            )
        )
    )
    adaption_settings = Settings(
        _env_file=None,
        ADAPTION_API_KEY="pt_test_mock",
        ADAPTION_MODEL="adaption-mock",
    )
    wrapper = AdaptionClientWrapper(settings=adaption_settings, client_factory=lambda: fake_sdk)
    client.app.state.llm._centralized = CentralizedLLMService(client=wrapper, settings=adaption_settings)

    evaluator = client.app.state.evaluator
    evaluator.data_dir = tmp_path / "subsets"
    evaluator.reports_dir = tmp_path / "reports"

    res = client.post("/api/v1/eval/run", json={
        **SCOPE,
        "benchmark": "enterprise_rag",
        "max_questions": 10,
        "top_k": 5,
    })
    assert res.status_code == 200, res.text
    report = res.json()["data"]
    assert report["total_questions"] == 4
    assert report["overall_retrieval"]["recall_at_5"] >= 0.5
    assert report["overall_answer"]["abstention_accuracy"] == 1.0

    latest = client.get("/api/v1/eval/latest")
    assert latest.status_code == 200
    assert (tmp_path / "reports" / "eval_report.md").exists()
