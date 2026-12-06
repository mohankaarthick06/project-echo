import os

import httpx
import streamlit as st

API_BASE = os.environ.get("TRIVORA_API_URL", "http://127.0.0.1:8000")

st.set_page_config(page_title="TRIVORA | Organizational Knowledge & Meeting Intelligence", layout="wide")
st.title("TRIVORA — Organizational Knowledge Retrieval & Meeting Intelligence")
st.caption("Project Echo: Hybrid RAG (Qdrant + BM25 + RRF) • AMI Audio & Meeting Intelligence • EnterpriseRAG & QMSum Evaluation")


def api_get(path: str, params: dict | None = None):
    with httpx.Client(timeout=120.0) as client:
        r = client.get(f"{API_BASE}{path}", params=params)
        r.raise_for_status()
        return r.json()["data"]


def api_post(path: str, json_body: dict | None = None, params: dict | None = None):
    with httpx.Client(timeout=180.0) as client:
        r = client.post(f"{API_BASE}{path}", json=json_body, params=params)
        r.raise_for_status()
        return r.json()["data"]


with st.sidebar:
    st.header("Workspace Scope")
    org_id = st.text_input("Organization ID", value="org_demo")
    project_id = st.text_input("Project ID", value="project_echo")
    st.divider()
    try:
        health = api_get("/health/ready")
        st.success(f"Backend: {health.get('status', 'ready')}")
    except Exception as exc:
   
        st.error(f"Backend unreachable at {API_BASE}: {exc}")
        st.info("Start API from `backend/` with: `python -m uvicorn app.main:app --reload`")

    if st.button("Load Built-in Demo Corpus", use_container_width=True):
        try:
            res = api_post("/api/v1/enterprise/load-demo", params={"organization_id": org_id, "project_id": project_id})
            st.success(f"Loaded {res['ingested_count']} new / {res['existing_count']} existing docs ({res['total_chunks']} chunks)")
        except Exception as exc:
            st.error(str(exc))

tab_qa, tab_meetings, tab_corpus, tab_eval = st.tabs([
    "Ask & Hybrid Search",
    "Audio & Meeting Intelligence",
    "Corpus & Ingestion",
    "Evaluation Dashboard",
])

with tab_qa:
    st.subheader("Organizational Knowledge Q&A")
    col_q, col_f = st.columns([3, 1])
    with col_q:
        question = st.text_input(
            "Ask across emails, Slack, meetings, docs, tickets, GitHub & KB",
            placeholder="What is the cutover deadline for the Qdrant migration?",
        )
    with col_f:
        top_k = st.slider("Top-K Evidence", min_value=3, max_value=20, value=8)

    kt_options = [
        "email", "slack_message", "meeting_transcript", "project_document",
        "technical_discussion", "project_ticket", "knowledge_base",
    ]
    selected_kts = st.multiselect("Filter by Knowledge Type (optional)", kt_options)
    expand_refs = st.checkbox("Expand Cross-Document References", value=True)

    c1, c2 = st.columns(2)
    ask_clicked = c1.button("Ask Assistant", type="primary", use_container_width=True)
    search_clicked = c2.button("Hybrid Search Only", use_container_width=True)

    if ask_clicked and question.strip():
        try:
            ans = api_post("/api/v1/qa/ask", {
                "organization_id": org_id,
                "project_id": project_id,
                "question": question,
                "top_k": top_k,
                "knowledge_types": selected_kts or None,
                "expand_references": expand_refs,
            })
            st.markdown("### Answer")
            if ans.get("abstained"):
                st.warning(ans["answer"])
            else:
                st.info(ans["answer"])
            if ans.get("conflicts_detected"):
                st.warning("Potential conflict detected: " + "; ".join(ans.get("conflict_notes", [])))
            m1, m2, m3 = st.columns(3)
            m1.metric("Confidence", f"{ans['confidence']:.2f}")
            m2.metric("LLM Provider", ans["llm_provider"])
            m3.metric("Latency", f"{ans['latency_ms']} ms")

            st.markdown("### Citations & Retrieved Evidence")
            for cit in ans.get("citations", []):
                with st.expander(f"[{cit['index']}] {cit['title']} ({cit['source_type']} / {cit['knowledge_type']}) — score {cit['score']:.4f}"):
                    st.write(cit["excerpt"])
                    st.caption(f"Document ID: `{cit['document_id']}` | External ID: `{cit.get('external_doc_id')}`")
        except Exception as exc:
            st.error(str(exc))

    if search_clicked and question.strip():
        try:
            res = api_post("/api/v1/retrieval/search", {
                "organization_id": org_id,
                "project_id": project_id,
                "query": question,
                "top_k": top_k,
                "knowledge_types": selected_kts or None,
                "expand_references": expand_refs,
                "mode": "hybrid",
            })
            st.write(f"Found {res['total_matches']} matches in {res['latency_ms']} ms")
            for i, item in enumerate(res["results"], start=1):
                tag = " (via reference)" if item.get("via_reference") else ""
                with st.expander(f"#{i} {item['title']}{tag} — RRF {item['score']:.4f} | Dense {item['dense_score']:.3f} | BM25 {item['bm25_score']:.2f}"):
                    st.write(item["chunk"]["content"])
                    st.caption(f"Type: {item['source_type']} / {item['chunk']['knowledge_type']} | Author: {item.get('author')} | Refs: {item.get('references')}")
        except Exception as exc:
            st.error(str(exc))

with tab_meetings:
    st.subheader("Audio-to-Transcript & Meeting Intelligence (AMI / Recordings)")
    m_col1, m_col2 = st.columns(2)

    with m_col1:
        st.markdown("#### Upload Meeting Audio")
        audio_title = st.text_input("Meeting Title", value="Sprint Planning Audio")
        audio_file = st.file_uploader("Upload WAV / MP3 / M4A / OGG / FLAC", type=["wav", "mp3", "m4a", "ogg", "flac", "webm"])
        if st.button("Transcribe & Extract Intelligence", disabled=audio_file is None):
            try:
                with httpx.Client(timeout=180.0) as client:
                    r = client.post(
                        f"{API_BASE}/api/v1/meetings/transcribe-audio",
                        data={"organization_id": org_id, "project_id": project_id, "title": audio_title, "index_into_rag": "true"},
                        files={"file": (audio_file.name, audio_file.getvalue())},
                    )
                    r.raise_for_status()
                    st.session_state["last_meeting"] = r.json()["data"]
                    if st.session_state["last_meeting"].get("stt_provider") == "local-metadata":
                        st.warning("Recording metadata saved. Speech transcription was unavailable.")
                    else:
                        st.success("Audio transcribed, analyzed, and indexed into RAG!")
            except Exception as exc:
                st.error(str(exc))

    with m_col2:
        st.markdown("#### Analyze Dialogue Transcript")
        tr_title = st.text_input("Transcript Title", value="Product Design Sync (AMI Style)")
        sample_dialogue = (
            "Project Manager: Let's finalize the remote control prototype specs today.\n"
            "Industrial Designer: We agreed to use a curved ergonomic rubber casing with kinetic battery.\n"
            "User Interface: I'll deliver the LCD button layout mockup by Friday.\n"
            "Marketing: Should we include speech recognition in the basic model?"
        )
        dialogue_text = st.text_area("Speaker-attributed Dialogue", value=sample_dialogue, height=130)
        if st.button("Analyze Transcript"):
            try:
                m_out = api_post("/api/v1/meetings/analyze", {
                    "organization_id": org_id,
                    "project_id": project_id,
                    "title": tr_title,
                    "source_type": "ami",
                    "dialogue": dialogue_text,
                    "index_into_rag": True,
                })
                st.session_state["last_meeting"] = m_out
                st.success("Meeting analyzed and indexed!")
            except Exception as exc:
                st.error(str(exc))

    meeting = st.session_state.get("last_meeting")
    if meeting:
        st.divider()
        st.markdown(f"### Intelligence Report: {meeting['title']}")
        st.info(meeting["summary"])
        c_a, c_d, c_s = st.columns(3)
        with c_a:
            st.markdown("**Action Items**")
            for item in meeting.get("action_items", []):
                st.write(f"- **{item['owner']}**: {item['action']} *(deadline: {item.get('deadline') or 'TBD'})*")
        with c_d:
            st.markdown("**Decisions**")
            for dec in meeting.get("decisions", []):
                st.write(f"- {dec['decision']}")
        with c_s:
            st.markdown("**Speaker Participation**")
            for sp in meeting.get("speakers", []):
                st.write(f"- **{sp['speaker']}**: {sp['share_pct']}% ({sp['turn_count']} turns)")
        with st.expander("Full Timestamped Transcript"):
            for seg in meeting.get("transcript", []):
                ts = f"[{seg['start_time']}s - {seg['end_time']}s] " if seg.get("start_time") is not None else ""
                st.write(f"`{seg['turn_index']}` {ts}**{seg['speaker']}**: {seg['text']}")

with tab_corpus:
    st.subheader("Organizational Corpus Overview & File Upload")
    try:
        stats = api_get("/api/v1/enterprise/stats", {"organization_id": org_id, "project_id": project_id})
        s1, s2 = st.columns(2)
        s1.metric("Indexed Documents", stats["total_documents"])
        s2.metric("Indexed Chunks", stats["total_chunks"])
        if stats["by_knowledge_type"]:
            st.bar_chart({k: v["documents"] for k, v in stats["by_knowledge_type"].items()})
    except Exception as exc:
        st.warning(f"Could not fetch stats: {exc}")

    st.divider()
    st.markdown("#### Upload Document (PDF, DOCX, PPTX)")
    up_file = st.file_uploader("Choose PDF, DOCX, or PPTX", type=["pdf", "docx", "pptx"])
    up_kt = st.selectbox("Knowledge Type", ["project_document", "technical_report", "procedure", "presentation", "knowledge_base", "general"])
    if st.button("Upload & Index Document", disabled=up_file is None):
        try:
            with httpx.Client(timeout=120.0) as client:
                r = client.post(
                    f"{API_BASE}/api/v1/documents/upload",
                    data={"organization_id": org_id, "project_id": project_id, "knowledge_type": up_kt},
                    files={"file": (up_file.name, up_file.getvalue())},
                )
                r.raise_for_status()
                ingestion = r.json()["data"]["ingestion"]
                if ingestion["state"] == "failed":
                    st.error(ingestion.get("error_message") or "Document indexing failed.")
                else:
                    st.success(f"Indexed {up_file.name}: {ingestion['chunk_count']} chunks")
        except Exception as exc:
            st.error(str(exc))

with tab_eval:
    st.subheader("Evaluation Suite (EnterpriseRAG-Bench + QMSum + AMI)")
    b_col, q_col, k_col = st.columns(3)
    bench = b_col.selectbox("Benchmark", ["all", "enterprise_rag", "qmsum", "ami"])
    max_q = q_col.number_input("Max Questions", min_value=1, max_value=200, value=25)
    eval_k = k_col.number_input("Top-K", min_value=1, max_value=20, value=10)
    if st.button("Run Evaluation Benchmark", type="primary"):
        try:
            with st.spinner("Running retrieval & answer evaluation..."):
                rep = api_post("/api/v1/eval/run", {
                    "organization_id": org_id,
                    "project_id": project_id,
                    "benchmark": bench,
                    "max_questions": int(max_q),
                    "top_k": int(eval_k),
                })
                st.session_state["eval_report"] = rep
        except Exception as exc:
            st.error(str(exc))

    report = st.session_state.get("eval_report")
    if not report:
        try:
            report = api_get("/api/v1/eval/latest")
        except Exception:
            report = None

    if report:
        r_m = report["overall_retrieval"]
        a_m = report["overall_answer"]
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Recall@5", f"{r_m['recall_at_5']:.3f}")
        c2.metric("MRR", f"{r_m['mrr']:.3f}")
        c3.metric("NDCG@10", f"{r_m['ndcg_at_10']:.3f}")
        c4.metric("Fact Completeness", f"{a_m['fact_completeness']:.3f}")
        c5.metric("Semantic Sim", f"{a_m['semantic_similarity']:.3f}")

        st.markdown("#### Category Breakdown")
        rows = [
            {
                "Category": cat["category"],
                "Count": cat["count"],
                "Recall@5": cat["retrieval"]["recall_at_5"],
                "MRR": cat["retrieval"]["mrr"],
                "NDCG@10": cat["retrieval"]["ndcg_at_10"],
                "Completeness": cat["answer"]["fact_completeness"],
                "ROUGE-L": cat["answer"]["rouge_l_f1"],
                "Semantic Sim": cat["answer"]["semantic_similarity"],
            }
            for cat in report.get("by_category", [])
        ]
        st.dataframe(rows, use_container_width=True)
        with st.expander("Sample Predictions"):
            st.json(report.get("sample_predictions", []))

    st.divider()
    st.markdown("#### Adaption AI — Adaptive Data & Q&A Augmentation")
    try:
        ad_status = api_get("/api/v1/adaption/status")
        st.caption(f"Adaption AI Configured: **{ad_status['configured']}** | Model: `{ad_status['default_model']}`")
        if ad_status["configured"] and st.button("Generate Grounded Eval Q&A via Adaption AI"):
            with st.spinner("Generating synthetic evaluation Q&A from indexed chunks..."):
                gen = api_post("/api/v1/adaption/augment-qa", params={"organization_id": org_id, "project_id": project_id, "count": 5})
                st.json(gen)
    except Exception as exc:
        st.caption(f"Adaption AI status unavailable: {exc}")
