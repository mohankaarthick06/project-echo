import { sampleCurrentIssue, sampleEvidence, sampleHistoricalIssue, sampleOutcome, sampleRootCause, sampleSolution } from "./demo";
import { documentSource, memorySource, uniqueSources, withinDays } from "./format";
import type { EvidenceSource, GraphRelationship, IndexedDocument, MemoryRecord } from "./types";

export const graphCategories = {
  document: { label: "Documents", singular: "Document", fill: "#DCEAF7", outline: "#557EA1", tint: "#EBF3FB" },
  project: { label: "Projects", singular: "Project", fill: "#1B3048", outline: "#1B3048", tint: "#E4EBF1" },
  person: { label: "People", singular: "Person", fill: "#E9E4F5", outline: "#746A96", tint: "#F3EFFB" },
  incident: { label: "Historical incidents", singular: "Incident", fill: "#F2B7AF", outline: "#A44F45", tint: "#FBEEEB" },
  solution: { label: "Solutions", singular: "Solution", fill: "#D9EBDF", outline: "#4A8064", tint: "#EAF5ED" },
  topic: { label: "Topics & technologies", singular: "Topic", fill: "#F0D7AA", outline: "#986D32", tint: "#FAF1E0" },
} as const;
export type GraphCategory = keyof typeof graphCategories;
export const categoryKeys = Object.keys(graphCategories) as GraphCategory[];

export interface KnowledgeNode {
  id: string;
  title: string;
  category: GraphCategory;
  projects: string[];
  department?: string;
  date?: string;
  dateLabel?: string;
  description?: string;
  evidence: EvidenceSource[];
}

export interface KnowledgeEdge {
  id: string;
  source: string;
  target: string;
  label: string;
  crossProject: boolean;
  evidence: EvidenceSource[];
}

export type KnowledgeNetwork = { nodes: KnowledgeNode[]; edges: KnowledgeEdge[] };

function resolveCategory(value: string): GraphCategory {
  if (["issue", "problem", "incident", "historical_incident", "event"].includes(value)) return "incident";
  if (["document", "project", "person", "solution"].includes(value)) return value as GraphCategory;
  return "topic";
}

function sentenceLabel(content: string, fallback: string) {
  const text = content.trim().split(/\n|(?<=[.!?])\s/)[0];
  return text ? text.length > 50 ? text.slice(0, 47).trimEnd() + "…" : text : fallback;
}

export function buildKnowledgeNetwork(
  relationships: GraphRelationship[], memories: MemoryRecord[], documents: IndexedDocument[],
): KnowledgeNetwork {
  const memoriesById = new Map(memories.map((row) => [`memory:${row.memory_id}`, row]));
  const documentsById = new Map(documents.map((row) => [row.id, row]));
  const evidenceByChunk = new Map(memories.map((row) => [row.source_chunk_id, row]));
  const entitiesById = new Map<string, { title: string; records: MemoryRecord[] }>();
  for (const row of memories) {
    for (const entity of row.entities || []) {
      const id = `entity:${entity.entity_type}:${entity.normalized_name}`;
      const existing = entitiesById.get(id) || { title: entity.name, records: [] };
      existing.records.push(row);
      entitiesById.set(id, existing);
    }
  }

  const nodes = new Map<string, KnowledgeNode>();
  const edges = new Map<string, Omit<KnowledgeEdge, "crossProject">>();
  function addNode(id: string, type: string, sources: EvidenceSource[]) {
    let node = nodes.get(id);
    if (!node) {
      const memory = memoriesById.get(id);
      const document = documentsById.get(id);
      const entity = entitiesById.get(id);
      const category = resolveCategory(memory?.memory_type || type);
      const projectId = id.startsWith("project:") || id.startsWith("issue:") ? id.slice(id.lastIndexOf(":") + 1) : "";
      const entityProjects = entity?.records.map(({ project_id }) => project_id) || [];
      const documentEvidence = type === "document" ? sources.find((source) => source.documentId === id) : undefined;
      node = {
        id,
        title: memory ? sentenceLabel(memory.content, "Memory record")
          : document?.source_name || documentEvidence?.title || entity?.title || (projectId && (category === "project" || category === "incident")
            ? (category === "incident" ? `Issue in ${projectId}` : projectId)
            : id.replace(/^entity:[^:]+:/, "").replaceAll("_", " ")),
        category,
        projects: Array.from(new Set([memory?.project_id, document?.project_id, documentEvidence?.project, projectId, ...entityProjects]
          .filter((value): value is string => Boolean(value)))),
        date: document?.ingestion?.updated_at || memory?.timestamp || document?.created_at,
        dateLabel: document?.ingestion?.updated_at ? "Last updated" : "Record date",
        description: memory?.content,
        evidence: [],
      };
      nodes.set(id, node);
    }
    node.evidence = uniqueSources([...node.evidence, ...sources]);
  }

  for (const relationship of relationships) {
    if (!relationship.source_id || !relationship.target_id) continue;
    const documentId = relationship.source_document_id;
    const memory = relationship.source_chunk_id ? evidenceByChunk.get(relationship.source_chunk_id) : undefined;
    const document = documentId ? documentsById.get(documentId) : undefined;
    const evidence: EvidenceSource[] = documentId ? [{
      title: document?.source_name || memory?.source_name || documentId,
      documentId,
      project: document?.project_id || memory?.project_id,
      chunkId: relationship.source_chunk_id,
      excerpt: relationship.evidence,
      page: memory?.page_number,
    }] : [];
    addNode(relationship.source_id, relationship.source_type, evidence);
    addNode(relationship.target_id, relationship.target_type, evidence);
    if (documentId && documentId !== relationship.source_id && documentId !== relationship.target_id) {
      addNode(documentId, "document", evidence);
      const id = `source:${relationship.source_id}:${documentId}`;
      const previous = edges.get(id);
      edges.set(id, { id, source: relationship.source_id, target: documentId, label: "documented in",
        evidence: uniqueSources([...(previous?.evidence || []), ...evidence]) });
    }
    const id = relationship.relationship_id;
    const label = relationship.relationship_type.toLowerCase().replaceAll("_", " ");
    edges.set(id, { id, source: relationship.source_id, target: relationship.target_id, label, evidence });
  }

  for (const node of nodes.values()) {
    const memory = memoriesById.get(node.id);
    const doc = documentsById.get(node.id);
    if (memory && node.evidence.length === 0) node.evidence = [memorySource(memory)];
    if (doc && node.evidence.length === 0) node.evidence = [documentSource(doc)];
  }

  return {
    nodes: [...nodes.values()],
    edges: [...edges.values()].map((edge) => {
      const source = nodes.get(edge.source)?.projects || [];
      const target = nodes.get(edge.target)?.projects || [];
      return { ...edge, crossProject: Boolean(source.length && target.length && !source.some((project) => target.includes(project))) };
    }),
  };
}

export function findGraphNode(node: KnowledgeNode, query: string) {
  return [node.id, node.title, node.description, node.category, node.department, ...node.projects,
    ...node.evidence.flatMap((source) => [source.title, source.documentId])]
    .some((value) => value?.toLowerCase().includes(query.trim().toLowerCase()));
}

export function filterNetwork(network: KnowledgeNetwork, categories: Set<GraphCategory>, project: string,
  department: string, date: string, seeds: Set<string> | null): KnowledgeNetwork {
  let nodes = network.nodes.filter((node) =>
    categories.has(node.category) && (!project || node.projects.includes(project))
    && (!department || (department === "unrecorded" ? !node.department : node.department === department))
    && withinDays(node.date, date)
  );
  const allowed = new Set(nodes.map(({ id }) => id));
  let edges = network.edges.filter(({ source, target }) => allowed.has(source) && allowed.has(target));
  if (seeds?.size) {
    const neighbors = new Set(seeds);
    for (const edge of edges) {
      if (seeds.has(edge.source) || seeds.has(edge.target)) {
        neighbors.add(edge.source);
        neighbors.add(edge.target);
      }
    }
    nodes = nodes.filter(({ id }) => neighbors.has(id));
    edges = edges.filter(({ source, target }) => neighbors.has(source) && neighbors.has(target));
  }
  return { nodes, edges };
}

const atlas = "Project Atlas";
const nova = "Project Nova";
const platform = "Platform Engineering";
const payments = "Payments";
const novaAlert: EvidenceSource = {
  title: "Nova peak-traffic alert",
  documentId: "sample-nova-alert",
  project: nova,
  page: 1,
  excerpt: "Payment authorization requests exceeded the gateway timeout during peak traffic. The alert did not establish the root cause.",
};
const node = (id: string, title: string, category: GraphCategory, project: string, department: string,
  description?: string, evidence: EvidenceSource[] = []): KnowledgeNode => ({
  id, title, category, projects: [project], department, description, evidence,
  date: project === atlas ? "2026-08-19" : "2026-11-30", dateLabel: "Last updated",
});

const demoNodes = [
  node("sample-timeout", "Timeout Incident", "incident", nova, payments, `${sampleCurrentIssue} in Project Nova. Atlas is a historical comparison. Nova’s root cause is still open.`, [novaAlert]),
  node("sample-payment-api", "Payment API", "topic", nova, payments, "Payment authorization during peak checkout traffic."),
  node("sample-nova", nova, "project", nova, payments),
  node("sample-nova-report", "Peak-traffic Alert", "document", nova, payments, "Nova’s monitoring record for the current payment timeouts.", [novaAlert]),
  node("sample-pool-exhaustion", "Connection Pool Exhaustion", "incident", atlas, platform, `${sampleHistoricalIssue}. ${sampleRootCause}`, [sampleEvidence[0]]),
  node("sample-optimization", "Database Optimization", "solution", atlas, platform, `${sampleSolution} ${sampleOutcome}`, sampleEvidence.slice(1)),
  node("sample-atlas", atlas, "project", atlas, platform),
  node("sample-postmortem", "Incident Report", "document", atlas, platform, "Atlas’s documented root cause and timeline.", [sampleEvidence[0]]),
  node("sample-runbook", "Payment Service Runbook", "document", atlas, platform, "Connection pooling and bounded acquisition guidance.", [sampleEvidence[1]]),
  node("sample-validation", "Load Test Notes", "document", atlas, platform, "Records the result of repeating peak load after rollout.", [sampleEvidence[2]]),
  node("sample-connection-pool", "Connection Pooling", "topic", atlas, platform, "Reuse database connections across short transactions.", [sampleEvidence[1]]),
  node("sample-maya", "Maya Chen", "person", atlas, platform, "Named as the incident reviewer in the illustrative Atlas record.", [sampleEvidence[0]]),
];

const demoLinks: [string, string, string, boolean?, EvidenceSource?][] = [
  ["sample-timeout", "sample-pool-exhaustion", "similar to", true, sampleEvidence[0]],
  ["sample-timeout", "sample-payment-api", "affects"],
  ["sample-timeout", "sample-nova-report", "documented in", false, novaAlert],
  ["sample-payment-api", "sample-nova", "belongs to"],
  ["sample-pool-exhaustion", "sample-optimization", "resolved by", false, sampleEvidence[1]],
  ["sample-pool-exhaustion", "sample-atlas", "belongs to"],
  ["sample-pool-exhaustion", "sample-postmortem", "documented in", false, sampleEvidence[0]],
  ["sample-optimization", "sample-runbook", "documented in", false, sampleEvidence[1]],
  ["sample-optimization", "sample-validation", "validated in", false, sampleEvidence[2]],
  ["sample-optimization", "sample-connection-pool", "uses"],
  ["sample-maya", "sample-postmortem", "reviewed"],
  ["sample-connection-pool", "sample-payment-api", "related to", true, sampleEvidence[1]],
];

export const demoNetwork: KnowledgeNetwork = {
  nodes: demoNodes,
  edges: demoLinks.map(([source, target, label, crossProject = false, sourceEvidence], index) => ({
    id: `sample-link-${index}`, source, target, label, crossProject, evidence: sourceEvidence ? [sourceEvidence] : [],
  })),
};
