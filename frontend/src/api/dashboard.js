import { apiClient } from "./axios";
import { listDocuments, getEnterpriseStats } from "./documents";
import { listMemories } from "./memory";
import { listRelationships, getConflicts } from "./graph";
import { listNotifications } from "./discovery";
import { getRagHealth } from "./rag";

/**
 * Aggregate Overview metrics strictly from real backend endpoints.
 * Any unavailable endpoint is reported explicitly rather than fabricated.
 */
export async function fetchDashboardOverview({ organizationId, projectId, principalId }) {
  const [
    docsResult,
    statsResult,
    memoriesResult,
    relsResult,
    conflictsResult,
    noticesResult,
    ragHealthResult,
    readyResult,
  ] = await Promise.allSettled([
    listDocuments({ organizationId, projectId, limit: 25 }),
    getEnterpriseStats({ organizationId, projectId }),
    listMemories({ organizationId, projectId }),
    listRelationships({ organizationId }),
    getConflicts({ organizationId, projectId }),
    listNotifications({ organizationId, projectId, limit: 10, principalId }),
    getRagHealth(),
    apiClient.get("/health/ready"),
  ]);

  const errors = {};
  const documents =
    docsResult.status === "fulfilled" ? docsResult.value.items || [] : [];
  if (docsResult.status === "rejected") errors.documents = docsResult.reason;

  const stats = statsResult.status === "fulfilled" ? statsResult.value : null;
  if (statsResult.status === "rejected") errors.stats = statsResult.reason;

  const memories =
    memoriesResult.status === "fulfilled" ? memoriesResult.value || [] : [];
  if (memoriesResult.status === "rejected") errors.memories = memoriesResult.reason;

  const relationships =
    relsResult.status === "fulfilled" ? relsResult.value || [] : [];
  if (relsResult.status === "rejected") errors.relationships = relsResult.reason;

  const conflicts =
    conflictsResult.status === "fulfilled" ? conflictsResult.value || [] : [];
  if (conflictsResult.status === "rejected") errors.conflicts = conflictsResult.reason;

  const notifications =
    noticesResult.status === "fulfilled" ? noticesResult.value.items || [] : [];
  if (noticesResult.status === "rejected") errors.notifications = noticesResult.reason;

  const ragHealth =
    ragHealthResult.status === "fulfilled" ? ragHealthResult.value : null;
  const backendReady =
    readyResult.status === "fulfilled" && readyResult.value?.data?.data?.status === "ready";

  return {
    documents,
    stats,
    memories,
    relationships,
    conflicts,
    notifications,
    ragHealth,
    backendReady,
    errors,
  };
}

export async function fetchSystemHealth() {
  const [liveRes, readyRes, ragRes] = await Promise.allSettled([
    apiClient.get("/health"),
    apiClient.get("/health/ready"),
    getRagHealth(),
  ]);
  return {
    live: liveRes.status === "fulfilled" ? liveRes.value.data?.data : null,
    ready: readyRes.status === "fulfilled" ? readyRes.value.data?.data : null,
    readyError: readyRes.status === "rejected" ? readyRes.reason : null,
    rag: ragRes.status === "fulfilled" ? ragRes.value : null,
    ragError: ragRes.status === "rejected" ? ragRes.reason : null,
  };
}
