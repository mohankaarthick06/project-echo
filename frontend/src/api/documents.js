import { apiClient, extractApiError } from "./axios";

/**
 * List documents for the active organization and project.
 * Response envelope: { data: { items, limit, offset } }
 */
export async function listDocuments({ organizationId, projectId, limit = 50, offset = 0 }) {
  const res = await apiClient.get("/api/v1/documents", {
    params: {
      organization_id: organizationId,
      project_id: projectId,
      limit,
      offset,
    },
  });
  return res.data?.data || { items: [], limit, offset };
}

/**
 * Upload a PDF, DOCX, or PPTX file with multipart FormData and progress callback.
 */
export async function uploadDocument(
  { file, organizationId, projectId, principalId, knowledgeType = "general" },
  onUploadProgress
) {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("organization_id", organizationId);
  formData.append("project_id", projectId);
  formData.append("knowledge_type", knowledgeType);

  const res = await apiClient.post("/api/v1/documents/upload", formData, {
    headers: {
      "Content-Type": "multipart/form-data",
      ...(principalId ? { "X-Principal-ID": principalId } : {}),
    },
    onUploadProgress,
  });
  return res.data?.data;
}

export async function getDocument({ documentId, organizationId, projectId }) {
  const res = await apiClient.get(`/api/v1/documents/${documentId}`, {
    params: { organization_id: organizationId, project_id: projectId },
  });
  return res.data?.data;
}

export async function getDocumentStatus({ documentId, organizationId, projectId }) {
  const res = await apiClient.get(`/api/v1/documents/${documentId}/status`, {
    params: { organization_id: organizationId, project_id: projectId },
  });
  return res.data?.data;
}

export async function reindexDocument({ documentId, organizationId, projectId }) {
  const res = await apiClient.post(`/api/v1/documents/${documentId}/reindex`, null, {
    params: { organization_id: organizationId, project_id: projectId },
  });
  return res.data?.data;
}

export async function deleteDocument({ documentId, organizationId, projectId }) {
  await apiClient.delete(`/api/v1/documents/${documentId}`, {
    params: { organization_id: organizationId, project_id: projectId },
  });
}

export async function getEnterpriseStats({ organizationId, projectId }) {
  const res = await apiClient.get("/api/v1/enterprise/stats", {
    params: { organization_id: organizationId, project_id: projectId },
  });
  return res.data?.data;
}

export async function loadDemoCorpus({ organizationId, projectId }) {
  const res = await apiClient.post("/api/v1/enterprise/load-demo", null, {
    params: { organization_id: organizationId, project_id: projectId },
  });
  return res.data?.data;
}

export { extractApiError };
