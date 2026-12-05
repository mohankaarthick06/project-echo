import { apiClient, extractApiError } from "./axios";

/**
 * Member 2 RAG endpoints (direct Pydantic JSON, not wrapped in {data}).
 */
export async function queryRag({
  query,
  organizationId,
  projectId,
  conversationId = null,
  topK = 8,
  enableQueryRewriting = true,
  enableQueryExpansion = true,
  enableReranking = true,
  enableMmr = true,
  enableCompression = true,
}) {
  const res = await apiClient.post("/api/v1/rag/query", {
    query,
    organization_id: organizationId,
    project_id: projectId,
    conversation_id: conversationId || undefined,
    top_k: topK,
    enable_query_rewriting: enableQueryRewriting,
    enable_query_expansion: enableQueryExpansion,
    enable_reranking: enableReranking,
    enable_mmr: enableMmr,
    enable_compression: enableCompression,
  });
  return res.data;
}

export async function createConversation({ organizationId, projectId, title = null }) {
  const res = await apiClient.post("/api/v1/rag/conversations", {
    organization_id: organizationId,
    project_id: projectId,
    title: title || undefined,
  });
  return res.data;
}

export async function getConversation({ conversationId, organizationId, projectId }) {
  const res = await apiClient.get(`/api/v1/rag/conversations/${conversationId}`, {
    params: {
      organization_id: organizationId,
      project_id: projectId,
    },
  });
  return res.data;
}

export async function getRagHealth() {
  const res = await apiClient.get("/api/v1/rag/health");
  return res.data;
}

export { extractApiError };
