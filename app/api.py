from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile

from app.errors import AppError
from app.schemas import ApiResponse, DocumentOut, DocumentPage, ErrorResponse, IngestionStatus, KnowledgeType, ScopeId
from app.services.ingestion import IngestionService


router = APIRouter(
    prefix="/api/v1/documents", tags=["documents"],
    responses={code: {"model": ErrorResponse} for code in (404, 409, 413, 415, 422, 500, 503)},
)


def get_ingestion(request: Request) -> IngestionService:
    return request.app.state.ingestion


Ingestion = Annotated[IngestionService, Depends(get_ingestion)]


@router.post("/upload", status_code=201, responses={200: {"model": ApiResponse[DocumentOut], "description": "Existing upload"}})
def upload(response: Response, service: Ingestion, file: Annotated[UploadFile, File()],
           organization_id: Annotated[ScopeId, Form()], project_id: Annotated[ScopeId, Form()],
           knowledge_type: Annotated[KnowledgeType, Form()] = "general") -> ApiResponse[DocumentOut]:
    filename = file.filename or ""
    try:
        service.documents.validate_name(filename)
        maximum = service.documents.max_upload_bytes
        if file.size is not None and file.size > maximum:
            raise AppError(413, "upload_too_large", "The document exceeds the upload size limit.")
        source = file.file.read(maximum + 1)
    finally:
        file.file.close()
    document, created = service.upload(organization_id, project_id, filename, knowledge_type, source)
    if not created:
        response.status_code = 200
    return ApiResponse(data=document)


@router.get("")
def list_documents(service: Ingestion, organization_id: ScopeId, project_id: ScopeId,
                   limit: Annotated[int, Query(ge=1, le=200)] = 50,
                   offset: Annotated[int, Query(ge=0, le=2_147_483_647)] = 0) -> ApiResponse[DocumentPage]:
    return ApiResponse(data=service.documents.list(organization_id, project_id, limit, offset))


@router.get("/{document_id}")
def get_document(document_id: UUID, service: Ingestion, organization_id: ScopeId, project_id: ScopeId) -> ApiResponse[DocumentOut]:
    return ApiResponse(data=service.documents.get(organization_id, project_id, str(document_id)))


@router.get("/{document_id}/status")
def document_status(document_id: UUID, service: Ingestion, organization_id: ScopeId, project_id: ScopeId) -> ApiResponse[IngestionStatus]:
    document = service.documents.get(organization_id, project_id, str(document_id))
    return ApiResponse(data=document.ingestion)


@router.post("/{document_id}/reindex")
def reindex(document_id: UUID, service: Ingestion, organization_id: ScopeId, project_id: ScopeId) -> ApiResponse[DocumentOut]:
    return ApiResponse(data=service.reindex(organization_id, project_id, str(document_id)))


@router.delete("/{document_id}", status_code=204)
def delete(document_id: UUID, service: Ingestion, organization_id: ScopeId, project_id: ScopeId) -> Response:
    service.delete(organization_id, project_id, str(document_id))
    return Response(status_code=204)
