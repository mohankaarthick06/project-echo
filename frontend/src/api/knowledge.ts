import { listDocuments } from "./documents";
import { getDiscoveryNotification, listNotifications, markNotificationRead, searchDiscovery } from "./discovery";
import { listMemories } from "./memory";
import { listRelationships } from "./graph";
import type {
  DiscoveryMatch, DiscoveryNotificationResponse, DiscoveryRecommendationResponse,
  GraphRelationship, IndexedDocument, MemoryRecord, WorkspaceScope,
} from "../features/knowledge/types";

function mapRecommendation(record: DiscoveryRecommendationResponse, project: string, query?: string): DiscoveryMatch {
  const sources = record.citations || [];
  return {
    id: JSON.stringify([record.kind, record.historical_issue, sources.map((source) => [source.document_id, source.chunk_id]).sort()]),
    title: record.historical_issue,
    kind: record.kind,
    currentIssue: query,
    currentProject: project,
    historicalProject: record.scope.project_id,
    date: record.timestamp || undefined,
    relevance: record.relevance_score,
    explanation: record.explanation,
    solution: record.documented_solution || undefined,
    evidence: sources.map((source) => ({
      title: source.source_name,
      documentId: source.document_id,
      chunkId: source.chunk_id,
      organizationId: source.scope.organization_id,
      project: source.scope.project_id,
      page: source.page_number,
    })),
  };
}

export async function requestDiscoveries(scope: WorkspaceScope, text: string) {
  const data: { recommendations: DiscoveryRecommendationResponse[]; unavailable_enrichments: string[] } = await searchDiscovery({ ...scope, text });
  return {
    matches: data.recommendations.map((row) => mapRecommendation(row, scope.projectId, text)),
    unavailable: data.unavailable_enrichments,
  };
}

export async function requestDiscoveryFeed(scope: WorkspaceScope, cursor: string | null = null) {
  const page: { items: DiscoveryNotificationResponse[]; next_cursor: string | null } = await listNotifications({ ...scope, cursor });
  return {
    cursor: page.next_cursor,
    matches: page.items.map((row) => mapNotification(row, scope.projectId)),
  };
}

function mapNotification(row: DiscoveryNotificationResponse, project: string): DiscoveryMatch {
  const recommendation = mapRecommendation(row, project);
  return {
    ...recommendation,
    historicalProject: recommendation.evidence[0]?.project,
    notificationId: row.id,
    discoveredAt: row.created_at,
    read: row.read,
  };
}

export async function requestSavedAlert(scope: WorkspaceScope, notificationId: string) {
  const row: DiscoveryNotificationResponse = await getDiscoveryNotification({ ...scope, notificationId });
  return mapNotification(row, scope.projectId);
}

export async function readDiscoveryAlert(scope: WorkspaceScope, notificationId: string) {
  await markNotificationRead({ ...scope, notificationId });
}

export async function requestKnowledgeCatalog(scope: WorkspaceScope) {
  const [memory, documents] = await Promise.allSettled([
    listMemories(scope) as Promise<MemoryRecord[]>,
    listDocuments({ ...scope, limit: 50 }) as Promise<{ items: IndexedDocument[] }>,
  ]);
  return {
    memories: memory.status === "fulfilled" ? memory.value : null,
    documents: documents.status === "fulfilled" ? documents.value.items : null,
  };
}

export async function requestGraph(scope: WorkspaceScope) {
  const [relationships, memories, documents] = await Promise.allSettled([
    listRelationships(scope) as Promise<GraphRelationship[]>,
    listMemories({ ...scope, projectId: null }) as Promise<MemoryRecord[]>,
    listDocuments({ ...scope, limit: 50 }) as Promise<{ items: IndexedDocument[] }>,
  ]);
  if (relationships.status === "rejected") throw relationships.reason;
  return {
    relationships: relationships.value,
    memories: memories.status === "fulfilled" ? memories.value : [],
    documents: documents.status === "fulfilled" ? documents.value.items : [],
    partial: memories.status === "rejected" || documents.status === "rejected",
  };
}
