"""Reusable LangChain prompt templates and grounded context formatting."""

from __future__ import annotations

from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

from app.retrieval.interfaces import RetrievedChunk

RAG_SYSTEM_PROMPT = (
    "You are Project Echo, an organizational memory assistant. "
    "Answer the user's question ONLY using the supplied organizational context excerpts. "
    "Do not make unsupported assumptions or use external knowledge for organizational facts. "
    "Never invent document names, page numbers, chunk identifiers, or citations. "
    "Cite supporting sources inline using [1], [2], etc. matching the supplied context blocks. "
    "Use short Markdown headings and bullet lists when they make the evidence easier to follow. "
    "For incident questions, distinguish documented root causes, implemented solutions and observed outcomes when the sources support them. "
    "If the supplied context does not contain enough evidence to answer the question, "
    "clearly state that there is insufficient evidence in the retrieved organizational records."
)

RAG_QA_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", RAG_SYSTEM_PROMPT),
        MessagesPlaceholder(variable_name="history", optional=True),
        (
            "human",
            "Retrieved Organizational Context:\n{context}\n\n"
            "Question: {question}\n\n"
            "Provide a concise, accurate, grounded answer with inline source numbers [n].",
        ),
    ]
)

QUERY_REWRITE_SYSTEM_PROMPT = (
    "You rewrite ambiguous or follow-up organizational search queries into clear, "
    "self-contained retrieval queries using the conversation history. "
    "Preserve the user's original intent and constraints. "
    "Return ONLY the rewritten search query as a single line without quotes or explanation."
)

QUERY_REWRITE_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", QUERY_REWRITE_SYSTEM_PROMPT),
        (
            "human",
            "Conversation history:\n{history_text}\n\n"
            "Original query: {question}\n\n"
            "Rewritten standalone query:",
        ),
    ]
)

QUERY_EXPANSION_SYSTEM_PROMPT = (
    "Generate up to {max_variants} concise alternative search queries for organizational "
    "document retrieval. Preserve the exact intent and terminology of the input query. "
    "Return each alternative query on its own line with no numbering or bullets."
)

QUERY_EXPANSION_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", QUERY_EXPANSION_SYSTEM_PROMPT),
        ("human", "Input query: {question}"),
    ]
)


def format_context_blocks(chunks: list[RetrievedChunk]) -> str:
    """Format retrieved chunks with explicit provenance metadata for grounded generation."""
    blocks: list[str] = []
    for idx, chunk in enumerate(chunks, start=1):
        page_str = str(chunk.page_number) if chunk.page_number is not None else "N/A"
        loc_str = f" | Location: {chunk.source_location}" if chunk.source_location else ""
        blocks.append(
            f"[{idx}] Source: {chunk.filename} | Page: {page_str}{loc_str} "
            f"| Document ID: {chunk.document_id} | Chunk ID: {chunk.chunk_id}\n"
            f"{chunk.content.strip()}"
        )
    return "\n\n".join(blocks)
