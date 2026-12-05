from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, Query, Request, UploadFile
from sqlalchemy import func, select

from app.datasets.enterprise_rag import generate_demo_enterprise_subset, load_enterprise_subset
from app.errors import AppError
from app.models import Document, DocumentIngestion, DocumentMetadata, IngestionState
from app.schemas import (
    ApiResponse,
    AskRequest,
    AskResponse,
    EnterpriseBatchIngestRequest,
    EnterpriseIngestResponse,
    ErrorResponse,
    EvalReportOut,
    EvalRunRequest,
    MeetingAnalyzeRequest,
    MeetingOut,
    ScopeId,
    SearchRequest,
    SearchResponse,
)

router = APIRouter(
    prefix="/api/v1",
    responses={code: {"model": ErrorResponse} for code in (404, 415, 422, 500, 503)},
)


@router.post("/enterprise/ingest", tags=["enterprise"])
def ingest_enterprise_batch(
    request: Request,
    payload: EnterpriseBatchIngestRequest,
) -> ApiResponse[EnterpriseIngestResponse]:
    res = request.app.state.enterprise.ingest_batch(
        payload.organization_id, payload.project_id, payload.documents,
    )
    return ApiResponse(data=res)


@router.post("/enterprise/load-demo", tags=["enterprise"])
def load_demo_corpus(
    request: Request,
    organization_id: ScopeId = "org_demo",
    project_id: ScopeId = "project_echo",
) -> ApiResponse[EnterpriseIngestResponse]:
    settings = request.app.state.settings
    data_dir = Path(settings.local_data_dir) / "subsets"
    docs, _ = load_enterprise_subset(
        data_dir / "demo_enterprise.jsonl",
        data_dir / "demo_questions.jsonl",
    )
    if not docs:
        docs, _ = generate_demo_enterprise_subset(data_dir)
    res = request.app.state.enterprise.ingest_batch(organization_id, project_id, docs)
    return ApiResponse(data=res)


@router.get("/enterprise/stats", tags=["enterprise"])
def enterprise_stats(
    request: Request,
    organization_id: ScopeId = "org_demo",
    project_id: ScopeId = "project_echo",
) -> ApiResponse[dict]:
    sessions = request.app.state.ingestion.documents.sessions
    with sessions() as session:
        kt_rows = session.execute(
            select(Document.knowledge_type, func.count(Document.id), func.sum(DocumentIngestion.chunk_count))
            .join(Document.ingestion)
            .where(
                Document.organization_id == organization_id,
                Document.project_id == project_id,
                DocumentIngestion.state == IngestionState.INDEXED,
            )
            .group_by(Document.knowledge_type)
        ).all()
        st_rows = session.execute(
            select(DocumentMetadata.source_type, func.count(Document.id))
            .join(Document, Document.id == DocumentMetadata.document_id)
            .join(Document.ingestion)
            .where(
                Document.organization_id == organization_id,
                Document.project_id == project_id,
                DocumentIngestion.state == IngestionState.INDEXED,
            )
            .group_by(DocumentMetadata.source_type)
        ).all()

    by_knowledge_type = {kt: {"documents": int(cnt), "chunks": int(chunks or 0)} for kt, cnt, chunks in kt_rows}
    by_source_type = {st: int(cnt) for st, cnt in st_rows}
    total_docs = sum(v["documents"] for v in by_knowledge_type.values())
    total_chunks = sum(v["chunks"] for v in by_knowledge_type.values())
    return ApiResponse(data={
        "organization_id": organization_id,
        "project_id": project_id,
        "total_documents": total_docs,
        "total_chunks": total_chunks,
        "by_knowledge_type": by_knowledge_type,
        "by_source_type": by_source_type,
    })


@router.post("/retrieval/search", tags=["retrieval"])
def hybrid_search(request: Request, payload: SearchRequest) -> ApiResponse[SearchResponse]:
    return ApiResponse(data=request.app.state.retrieval.search(payload))


@router.post("/qa/ask", tags=["qa"])
def ask_knowledge_base(request: Request, payload: AskRequest) -> ApiResponse[AskResponse]:
    return ApiResponse(data=request.app.state.rag.ask(payload))


@router.post("/meetings/analyze", tags=["meetings"])
def analyze_meeting(request: Request, payload: MeetingAnalyzeRequest) -> ApiResponse[MeetingOut]:
    return ApiResponse(data=request.app.state.meetings.analyze_and_store(payload))


@router.post("/meetings/transcribe-audio", tags=["meetings"])
def transcribe_and_analyze_audio(
    request: Request,
    file: Annotated[UploadFile, File()],
    organization_id: Annotated[ScopeId, Form()] = "org_demo",
    project_id: Annotated[ScopeId, Form()] = "project_echo",
    title: Annotated[str, Form()] = "Recorded Meeting",
    index_into_rag: Annotated[bool, Form()] = True,
) -> ApiResponse[MeetingOut]:
    filename = file.filename or "recording.wav"
    try:
        maximum = request.app.state.settings.max_upload_bytes
        audio_bytes = file.file.read(maximum + 1)
    finally:
        file.file.close()
    if len(audio_bytes) > request.app.state.settings.max_upload_bytes:
        raise AppError(413, "upload_too_large", "Audio file exceeds the maximum upload size.")

    stt_res = request.app.state.audio.transcribe(filename, audio_bytes)
    meeting = request.app.state.meetings.analyze_and_store(
        MeetingAnalyzeRequest(
            organization_id=organization_id,
            project_id=project_id,
            title=title or filename,
            source_type="audio_upload",
            segments=stt_res.segments,
            index_into_rag=index_into_rag,
        ),
        audio_filename=filename,
        duration_seconds=stt_res.duration_seconds,
        stt_provider=stt_res.provider,
    )
    return ApiResponse(data=meeting)


@router.get("/meetings", tags=["meetings"])
def list_meetings(
    request: Request,
    organization_id: ScopeId = "org_demo",
    project_id: ScopeId = "project_echo",
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> ApiResponse[list[MeetingOut]]:
    return ApiResponse(data=request.app.state.meetings.list_meetings(organization_id, project_id, limit=limit))


@router.get("/meetings/{meeting_id}", tags=["meetings"])
def get_meeting(
    request: Request,
    meeting_id: str,
    organization_id: ScopeId = "org_demo",
    project_id: ScopeId = "project_echo",
) -> ApiResponse[MeetingOut]:
    return ApiResponse(data=request.app.state.meetings.get_meeting(organization_id, project_id, meeting_id))


@router.post("/eval/run", tags=["evaluation"])
def run_evaluation(request: Request, payload: EvalRunRequest) -> ApiResponse[EvalReportOut]:
    return ApiResponse(data=request.app.state.evaluator.run(payload))


@router.get("/eval/latest", tags=["evaluation"])
def get_latest_evaluation(request: Request) -> ApiResponse[EvalReportOut]:
    report_path = Path(request.app.state.evaluator.reports_dir) / "eval_report.json"
    if not report_path.exists():
        raise AppError(404, "report_not_found", "No evaluation report has been generated yet.")
    return ApiResponse(data=EvalReportOut.model_validate_json(report_path.read_text(encoding="utf-8")))


@router.get("/adaption/status", tags=["adaption"])
def adaption_status(request: Request, probe_models: bool = False) -> ApiResponse[dict]:
    return ApiResponse(data=request.app.state.adaption.status(probe_models=probe_models))


@router.post("/adaption/augment-qa", tags=["adaption"])
def adaption_augment_qa(
    request: Request,
    organization_id: ScopeId = "org_demo",
    project_id: ScopeId = "project_echo",
    count: Annotated[int, Query(ge=1, le=20)] = 5,
) -> ApiResponse[dict]:
    return ApiResponse(data=request.app.state.adaption.generate_qa_pairs(organization_id, project_id, count=count))
