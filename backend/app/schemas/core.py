from datetime import datetime
from typing import Annotated, Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models import IngestionState


ScopeId = Annotated[str, StringConstraints(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]
KnowledgeType = Annotated[str, StringConstraints(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")]
T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    data: T


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict | list | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


class IngestionStatus(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: str
    state: IngestionState
    chunk_count: int
    started_at: datetime
    finished_at: datetime | None
    updated_at: datetime
    error_code: str | None
    error_message: str | None


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    project_id: str
    source_name: str
    file_type: str
    size_bytes: int
    content_sha256: str
    knowledge_type: str
    version: int
    prior_version_id: str | None
    created_at: datetime
    ingestion: IngestionStatus


class DocumentPage(BaseModel):
    items: list[DocumentOut]
    limit: int
    offset: int


class Chunk(BaseModel):
    chunk_id: str
    document_id: str
    organization_id: str
    project_id: str
    content: str
    page_number: int | None
    source_name: str
    knowledge_type: str


class ChunkMatch(BaseModel):
    chunk: Chunk
    score: float


class Health(BaseModel):
    status: str


# --- Enterprise Knowledge & Retrieval Schemas ---


class EnterpriseDocumentIn(BaseModel):
    external_doc_id: str | None = None
    source_name: str | None = None
    source_type: str = "general"
    knowledge_type: KnowledgeType = "general"
    title: str = ""
    content: str
    author: str | None = None
    channel_or_thread: str | None = None
    timestamp: str | None = None
    references: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class EnterpriseBatchIngestRequest(BaseModel):
    organization_id: ScopeId = "org_demo"
    project_id: ScopeId = "project_echo"
    documents: list[EnterpriseDocumentIn] = Field(min_length=1)


class EnterpriseIngestItemResult(BaseModel):
    document_id: str
    external_doc_id: str | None = None
    source_name: str
    knowledge_type: str
    chunk_count: int
    created: bool


class EnterpriseIngestResponse(BaseModel):
    ingested_count: int
    existing_count: int
    total_chunks: int
    items: list[EnterpriseIngestItemResult]


class SearchRequest(BaseModel):
    organization_id: ScopeId = "org_demo"
    project_id: ScopeId = "project_echo"
    query: str = Field(min_length=1)
    top_k: int = Field(default=8, ge=1, le=50)
    knowledge_types: list[str] | None = None
    source_types: list[str] | None = None
    document_id: str | None = None
    author: str | None = None
    expand_references: bool = True
    mode: Literal["hybrid", "dense", "bm25"] = "hybrid"


class RetrievedChunkOut(BaseModel):
    chunk: Chunk
    score: float
    dense_score: float = 0.0
    bm25_score: float = 0.0
    external_doc_id: str | None = None
    source_type: str = "upload"
    title: str = ""
    author: str | None = None
    channel_or_thread: str | None = None
    timestamp: str | None = None
    references: list[str] = Field(default_factory=list)
    via_reference: bool = False


class SearchResponse(BaseModel):
    query: str
    mode: str
    total_matches: int
    results: list[RetrievedChunkOut]
    latency_ms: float


class AskRequest(BaseModel):
    organization_id: ScopeId = "org_demo"
    project_id: ScopeId = "project_echo"
    question: str = Field(min_length=1)
    top_k: int = Field(default=8, ge=1, le=30)
    knowledge_types: list[str] | None = None
    source_types: list[str] | None = None
    document_id: str | None = None
    expand_references: bool = True


class CitationOut(BaseModel):
    index: int
    chunk_id: str
    document_id: str
    external_doc_id: str | None = None
    source_name: str
    source_type: str = "upload"
    knowledge_type: str
    title: str = ""
    page_number: int | None = None
    score: float
    excerpt: str


class AskResponse(BaseModel):
    question: str
    answer: str
    confidence: float
    abstained: bool = False
    conflicts_detected: bool = False
    conflict_notes: list[str] = Field(default_factory=list)
    citations: list[CitationOut] = Field(default_factory=list)
    retrieved_chunks: list[RetrievedChunkOut] = Field(default_factory=list)
    llm_provider: str = "local"
    latency_ms: float


# --- Meeting Intelligence & Audio Schemas ---


class TranscriptSegment(BaseModel):
    turn_index: int
    speaker: str = "Speaker"
    start_time: float | None = None
    end_time: float | None = None
    text: str


class ActionItem(BaseModel):
    owner: str = "Unassigned"
    action: str
    deadline: str | None = None
    priority: Literal["high", "medium", "low"] = "medium"
    evidence_turn: int | None = None


class DecisionItem(BaseModel):
    decision: str
    owner: str | None = None
    rationale: str | None = None
    evidence_turn: int | None = None


class TopicSegment(BaseModel):
    topic: str
    start_turn: int
    end_turn: int
    summary: str = ""


class SpeakerStat(BaseModel):
    speaker: str
    turn_count: int
    word_count: int
    share_pct: float


class MeetingAnalyzeRequest(BaseModel):
    organization_id: ScopeId = "org_demo"
    project_id: ScopeId = "project_echo"
    title: str = "Meeting Transcript"
    external_meeting_id: str | None = None
    source_type: str = "transcript"
    dialogue: str | None = None
    segments: list[TranscriptSegment] | None = None
    index_into_rag: bool = True


class MeetingOut(BaseModel):
    id: str
    organization_id: str
    project_id: str
    document_id: str | None = None
    external_meeting_id: str | None = None
    title: str
    source_type: str
    audio_filename: str | None = None
    duration_seconds: float | None = None
    transcript: list[TranscriptSegment]
    summary: str
    topics: list[TopicSegment]
    action_items: list[ActionItem]
    decisions: list[DecisionItem]
    open_questions: list[str]
    speakers: list[SpeakerStat]
    stt_provider: str | None = None
    llm_provider: str = "local"
    created_at: datetime


# --- Evaluation Schemas ---


class RetrievalMetricsOut(BaseModel):
    recall_at_1: float = 0.0
    recall_at_5: float = 0.0
    recall_at_10: float = 0.0
    precision_at_5: float = 0.0
    hit_rate_at_5: float = 0.0
    mrr: float = 0.0
    ndcg_at_10: float = 0.0


class AnswerMetricsOut(BaseModel):
    rouge_1_f1: float = 0.0
    rouge_l_f1: float = 0.0
    token_f1: float = 0.0
    fact_completeness: float = 0.0
    semantic_similarity: float = 0.0
    abstention_accuracy: float | None = None
    llm_judge_correctness: float | None = None
    llm_judge_completeness: float | None = None


class CategoryBreakdownOut(BaseModel):
    category: str
    count: int
    retrieval: RetrievalMetricsOut
    answer: AnswerMetricsOut


class EvalRunRequest(BaseModel):
    organization_id: ScopeId = "org_demo"
    project_id: ScopeId = "project_echo"
    benchmark: Literal["enterprise_rag", "qmsum", "ami", "all"] = "all"
    max_questions: int = Field(default=50, ge=1, le=500)
    top_k: int = Field(default=10, ge=1, le=30)
    use_llm_judge: bool = False


class EvalReportOut(BaseModel):
    generated_at: datetime
    organization_id: str
    project_id: str
    benchmarks_evaluated: list[str]
    total_questions: int
    overall_retrieval: RetrievalMetricsOut
    overall_answer: AnswerMetricsOut
    by_category: list[CategoryBreakdownOut]
    sample_predictions: list[dict[str, Any]] = Field(default_factory=list)
