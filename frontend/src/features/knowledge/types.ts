export interface WorkspaceScope {
  organizationId: string;
  projectId: string;
  principalId: string;
}

export interface EvidenceSource {
  title: string;
  documentId?: string;
  chunkId?: string;
  organizationId?: string;
  project?: string;
  page?: number | null;
  excerpt?: string;
}

export interface MemoryEntity {
  entity_id: string;
  entity_type: string;
  normalized_name: string;
  name: string;
}

export interface MemoryRecord {
  memory_id: string;
  project_id: string;
  memory_type: string;
  content: string;
  timestamp: string;
  source_document_id: string;
  source_chunk_id: string;
  source_name?: string | null;
  page_number?: number | null;
  is_superseded?: boolean;
  entities?: MemoryEntity[];
}

export interface IndexedDocument {
  id: string;
  project_id: string;
  source_name: string;
  knowledge_type: string;
  created_at: string;
  ingestion?: { state: string; finished_at?: string; updated_at?: string };
}

export interface GraphRelationship {
  relationship_id: string;
  relationship_type: string;
  source_type: string;
  source_id: string;
  target_type: string;
  target_id: string;
  source_document_id?: string;
  source_chunk_id?: string;
  evidence?: string;
}

export type DiscoveryKind = "historical_incident" | "documented_solution" | "historical_decision" | "reusable_lesson";

export interface DiscoveryMatch {
  id: string;
  kind: DiscoveryKind;
  title: string;
  currentIssue?: string;
  currentProject: string;
  historicalProject?: string;
  date?: string;
  discoveredAt?: string;
  resolvedAt?: string;
  department?: string;
  relevance?: number;
  rootCause?: string;
  solution?: string;
  outcome?: string;
  explanation?: string;
  evidence: EvidenceSource[];
  notificationId?: string;
  read?: boolean;
  example?: boolean;
}

export interface DiscoveryCitationResponse {
  scope: { organization_id: string; project_id: string };
  document_id: string;
  chunk_id: string;
  source_name: string;
  page_number?: number | null;
}

export interface DiscoveryRecommendationResponse {
  scope: { project_id: string };
  historical_issue: string;
  documented_solution?: string | null;
  relevance_score: number;
  explanation: string;
  kind: DiscoveryKind;
  timestamp?: string | null;
  citations: DiscoveryCitationResponse[];
}

export interface DiscoveryNotificationResponse extends DiscoveryRecommendationResponse {
  id: string;
  recommendation_ref: string;
  read: boolean;
  created_at: string;
}
