import type { DiscoveryMatch, EvidenceSource, IndexedDocument, MemoryRecord } from "./types";

export const sampleCurrentIssue = "Payment API timeout during peak traffic";
export const sampleHistoricalIssue = "Database connection exhaustion";
export const sampleRootCause = "Requests held database connections while waiting on downstream work. Peak checkout traffic exhausted the pool and queued requests reached the gateway timeout.";
export const sampleSolution = "Introduce transaction-level connection pooling, limit connection acquisition time, and return a retryable response before the gateway times out.";
export const sampleOutcome = "A repeat of the peak-traffic load test recorded zero pool-related payment timeouts after the rollout.";

export const sampleEvidence: EvidenceSource[] = [
  { title: "Atlas payment incident report", documentId: "sample-atlas-incident", project: "Project Atlas", page: 4, excerpt: "At peak checkout load, no database connections were available. Requests timed out waiting for the pool." },
  { title: "Atlas payment service runbook", documentId: "sample-atlas-runbook", project: "Project Atlas", page: 12, excerpt: "Use transaction-level pooling and bound acquisition time. When the pool is full, return a retryable response." },
  { title: "Peak traffic validation notes", documentId: "sample-atlas-validation", project: "Project Atlas", page: 3, excerpt: "The repeat load test finished with no payment timeouts attributed to database pool exhaustion." },
];

const sampleMigration: EvidenceSource = { title: "Atlas migration postmortem", documentId: "sample-atlas-migration", project: "Project Atlas", page: 6, excerpt: "Small backfill batches shortened lock duration. Add the final constraint during the maintenance window." };
const sampleDecision: EvidenceSource = { title: "Orion reliability decision log", documentId: "sample-orion-decisions", project: "Project Orion", page: 8, excerpt: "Keep retries at one service boundary and set an explicit retry budget to avoid amplifying downstream failures." };

export const sampleDiscoveries: DiscoveryMatch[] = [
  {
    id: "sample-payment", kind: "historical_incident", title: sampleHistoricalIssue, currentIssue: sampleCurrentIssue,
    currentProject: "Project Nova", historicalProject: "Project Atlas", department: "Platform Engineering", relevance: 0.94,
    resolvedAt: "2026-08-19", discoveredAt: "2026-11-30", rootCause: sampleRootCause, solution: sampleSolution, outcome: sampleOutcome,
    explanation: "Both cases involve timeouts at peak payment concurrency. Atlas documented how the team confirmed and resolved pool exhaustion.",
    evidence: sampleEvidence, example: true,
  },
  {
    id: "sample-migration", kind: "documented_solution", title: "Preventing long locks during backfills", currentIssue: "Checkout stalled while migrations ran",
    currentProject: "Project Nova", historicalProject: "Project Atlas", department: "Platform Engineering",
    relevance: 0.88, discoveredAt: "2026-11-27", date: "2026-08-21",
    solution: "Backfill in small batches and schedule the final constraint for the maintenance window.",
    evidence: [sampleMigration], example: true, read: true,
  },
  {
    id: "sample-retry", kind: "historical_decision", title: "Retry budgets for upstream timeouts", currentProject: "Project Nova",
    historicalProject: "Project Orion", department: "Reliability", relevance: 0.82, discoveredAt: "2026-11-25",
    explanation: "The decision log records why Orion moved retries to a single service boundary.",
    evidence: [sampleDecision], example: true, read: true,
  },
];

export const sampleDocuments: IndexedDocument[] = [...sampleEvidence, sampleMigration, sampleDecision].map((source) => ({
  id: source.documentId!, project_id: source.project!, source_name: source.title,
  knowledge_type: source === sampleMigration || source === sampleEvidence[0] ? "postmortem" : "technical_report",
  created_at: "2026-08-19", ingestion: { state: "indexed" },
}));

export const sampleMemories: MemoryRecord[] = [
  {
    memory_id: "sample-incident", project_id: "Project Atlas", memory_type: "problem", content: sampleHistoricalIssue,
    timestamp: "2026-08-19", source_document_id: sampleEvidence[0].documentId!, source_chunk_id: "sample-chunk-a",
    source_name: sampleEvidence[0].title, page_number: 4,
    entities: [{ entity_id: "sample-person", entity_type: "person", name: "Maya Chen", normalized_name: "maya chen" }],
  },
  {
    memory_id: "sample-solution", project_id: "Project Atlas", memory_type: "solution", content: sampleSolution,
    timestamp: "2026-08-19", source_document_id: sampleEvidence[1].documentId!, source_chunk_id: "sample-chunk-b",
    source_name: sampleEvidence[1].title, page_number: 12,
  },
  {
    memory_id: "sample-decision", project_id: "Project Orion", memory_type: "decision", content: "Keep automatic retries at a single service boundary.",
    timestamp: "2026-08-21", source_document_id: sampleDecision.documentId!, source_chunk_id: "sample-chunk-c",
    source_name: sampleDecision.title, page_number: 8,
  },
];
