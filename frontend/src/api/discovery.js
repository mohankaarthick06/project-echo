import { apiClient, extractApiError } from "./axios";

/**
 * Member 4 Forgotten Knowledge Discovery endpoints (enveloped in {data}).
 */
export async function searchDiscovery({ organizationId, projectId, text, principalId }) {
  const headers = principalId ? { "X-Principal-ID": principalId } : {};
  const res = await apiClient.post(
    "/api/v1/discovery/search",
    {
      organization_id: organizationId,
      project_id: projectId,
      text,
    },
    { headers, timeout: 180000 }
  );
  return res.data?.data || { recommendations: [], unavailable_enrichments: [] };
}

/** @param {{ organizationId: string, projectId: string, limit?: number, cursor?: string | null, principalId?: string | null }} scope */
export async function listNotifications({
  organizationId,
  projectId,
  limit = 20,
  cursor = null,
  principalId = null,
}) {
  const params = {
    organization_id: organizationId,
    project_id: projectId,
    limit,
  };
  if (cursor) params.cursor = cursor;
  const headers = principalId ? { "X-Principal-ID": principalId } : {};
  const res = await apiClient.get("/api/v1/discovery/notifications", {
    params,
    headers,
  });
  return res.data?.data || { items: [], next_cursor: null };
}

/** @param {{ notificationId: string, organizationId: string, projectId: string, principalId?: string | null }} scope */
export async function markNotificationRead({
  notificationId,
  organizationId,
  projectId,
  principalId = null,
}) {
  const headers = principalId ? { "X-Principal-ID": principalId } : {};
  const res = await apiClient.patch(
    `/api/v1/discovery/notifications/${notificationId}/read`,
    null,
    {
      params: { organization_id: organizationId, project_id: projectId },
      headers,
    }
  );
  return res.data?.data;
}

/** @param {{ notificationId: string, organizationId: string, projectId: string, principalId: string }} scope */
export async function getDiscoveryNotification({ notificationId, organizationId, projectId, principalId }) {
  const res = await apiClient.get(`/api/v1/discovery/notifications/${encodeURIComponent(notificationId)}`, {
    params: { organization_id: organizationId, project_id: projectId },
    headers: { "X-Principal-ID": principalId },
  });
  return res.data?.data;
}

export { extractApiError };
