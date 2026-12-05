import { apiClient, extractApiError } from "./axios";

/**
 * Member 3 Organizational Memory endpoints (require X-Organization-ID header).
 * @param {{ organizationId: string, projectId?: string | null, memoryType?: string | null, startDate?: string | null, endDate?: string | null }} scope
 */
export async function listMemories({
  organizationId,
  projectId = null,
  memoryType = null,
  startDate = null,
  endDate = null,
}) {
  const params = {};
  if (projectId) params.project_id = projectId;
  if (memoryType) params.memory_type = memoryType;
  if (startDate) params.start_date = startDate;
  if (endDate) params.end_date = endDate;

  const res = await apiClient.get("/api/v1/memory", {
    params,
    headers: { "X-Organization-ID": organizationId },
  });
  return res.data || [];
}

export async function getMemoryById({ memoryId, organizationId }) {
  const res = await apiClient.get(`/api/v1/memory/${memoryId}`, {
    headers: { "X-Organization-ID": organizationId },
  });
  return res.data;
}

export async function getMemoryHistory({ memoryId, organizationId }) {
  const res = await apiClient.get(`/api/v1/memory/history/${memoryId}`, {
    headers: { "X-Organization-ID": organizationId },
  });
  return res.data;
}

export async function extractMemories({ organizationId, chunks }) {
  const res = await apiClient.post(
    "/api/v1/memory/extract",
    {
      organization_id: organizationId,
      chunks,
    },
    {
      headers: { "X-Organization-ID": organizationId },
    }
  );
  return res.data;
}

export { extractApiError };
