import { apiClient, extractApiError } from "./axios";

/**
 * Member 3 Knowledge Graph, Conflicts & Decision Intelligence endpoints.
 */
export async function listRelationships({ organizationId }) {
  const res = await apiClient.get("/api/v1/graph/relationships", {
    headers: { "X-Organization-ID": organizationId },
  });
  return res.data || [];
}

export async function extractRelationships({ organizationId, projectId, memoryIds = [] }) {
  const res = await apiClient.post(
    "/api/v1/relationships/extract",
    {
      organization_id: organizationId,
      project_id: projectId,
      memory_ids: memoryIds,
    },
    {
      headers: { "X-Organization-ID": organizationId },
    }
  );
  return res.data || [];
}

export async function getConflicts({ organizationId, projectId = null }) {
  const params = {};
  if (projectId) params.project_id = projectId;
  const res = await apiClient.get("/api/v1/conflicts", {
    params,
    headers: { "X-Organization-ID": organizationId },
  });
  return res.data || [];
}

export async function getDecisionLookup({ memoryId, organizationId }) {
  const res = await apiClient.get(`/api/v1/decisions/${memoryId}`, {
    headers: { "X-Organization-ID": organizationId },
  });
  return res.data;
}

export { extractApiError };
