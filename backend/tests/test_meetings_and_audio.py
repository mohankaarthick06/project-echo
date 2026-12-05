from io import BytesIO
import wave

SCOPE = {"organization_id": "org_a", "project_id": "proj"}


def _make_wav_bytes(duration_sec: float = 0.5, sample_rate: int = 8000) -> bytes:
    buf = BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * int(duration_sec * sample_rate))
    return buf.getvalue()


def test_meeting_analyze_and_rag_search(client):
    dialogue = (
        "Project Manager: Let's finalize the remote control prototype specs today.\n"
        "Industrial Designer: We agreed to use a curved ergonomic rubber casing.\n"
        "User Interface: Action item: I'll deliver the LCD button layout mockup by Friday.\n"
        "Marketing: Should we include voice search in the basic model?"
    )
    res = client.post("/api/v1/meetings/analyze", json={
        **SCOPE,
        "title": "AMI Product Design Sync",
        "source_type": "ami",
        "dialogue": dialogue,
        "index_into_rag": True,
    })
    assert res.status_code == 200, res.text
    meeting = res.json()["data"]
    assert len(meeting["transcript"]) == 4
    assert len(meeting["speakers"]) == 4
    assert any("rubber casing" in d["decision"].lower() for d in meeting["decisions"])
    assert any("mockup" in a["action"].lower() for a in meeting["action_items"])
    assert len(meeting["open_questions"]) >= 1
    assert meeting["document_id"] is not None

    # Meeting list and detail
    listed = client.get("/api/v1/meetings", params=SCOPE).json()["data"]
    assert len(listed) == 1
    detail = client.get(f"/api/v1/meetings/{meeting['id']}", params=SCOPE).json()["data"]
    assert detail["title"] == "AMI Product Design Sync"

    # Searchable via RAG (with centralized Adaption LLM mock)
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
                                content="User Interface will deliver the LCD button layout mockup by Friday [1]."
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

    ask = client.post("/api/v1/qa/ask", json={
        **SCOPE,
        "question": "Who will deliver the LCD button layout mockup by Friday?",
        "knowledge_types": ["meeting_transcript"],
    })
    assert ask.status_code == 200
    assert "mockup" in ask.json()["data"]["answer"].lower()


def test_audio_transcription_endpoint(client):
    wav_data = _make_wav_bytes(0.4)
    res = client.post(
        "/api/v1/meetings/transcribe-audio",
        data={**SCOPE, "title": "Recorded Standup", "index_into_rag": "true"},
        files={"file": ("standup.wav", wav_data, "audio/wav")},
    )
    assert res.status_code == 200, res.text
    data = res.json()["data"]
    assert data["audio_filename"] == "standup.wav"
    assert data["duration_seconds"] == 0.4
    assert len(data["transcript"]) >= 1

    bad = client.post(
        "/api/v1/meetings/transcribe-audio",
        data={**SCOPE, "title": "Bad"},
        files={"file": ("notes.txt", b"not audio", "text/plain")},
    )
    assert bad.status_code == 415
