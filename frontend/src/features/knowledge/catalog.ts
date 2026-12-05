import type { DiscoveryMatch, EvidenceSource, IndexedDocument, MemoryRecord } from "./types";
import { documentSource, memorySource, uniqueSources } from "./format";

export const catalogCategories = {
  incidents: "Similar historical issues",
  documents: "Forgotten documents",
  solutions: "Previously implemented solutions",
  connections: "Cross-project recommendations",
  people: "Relevant team members",
  decisions: "Historical decisions",
  recent: "Recently rediscovered knowledge",
} as const;

export type CatalogCategory = keyof typeof catalogCategories;

export interface CatalogEntry {
  id: string;
  category: CatalogCategory;
  title: string;
  summary?: string;
  project?: string;
  department?: string;
  date?: string;
  relevance?: number;
  evidence: EvidenceSource[];
  match?: DiscoveryMatch;
}

const shorten = (text: string) => text.length > 85 ? text.slice(0, 82).trimEnd() + "…" : text;

export function buildDiscoveryCatalog(matches: DiscoveryMatch[], memories: MemoryRecord[], documents: IndexedDocument[], sample: boolean): CatalogEntry[] {
  const rows: CatalogEntry[] = [];
  const departments = new Map<string, string>();
  const evidenceByDocument = new Map<string, EvidenceSource>();

  for (const match of matches) {
    const common = {
      id: match.id, title: match.title, summary: match.solution || match.explanation,
      project: match.historicalProject, department: match.department, date: match.discoveredAt || match.resolvedAt || match.date,
      relevance: match.relevance, evidence: match.evidence, match,
    };
    if (match.department && match.historicalProject) departments.set(match.historicalProject, match.department);
    match.evidence.forEach((source) => { if (source.documentId) evidenceByDocument.set(source.documentId, source); });
    if (match.kind === "historical_incident") rows.push({ ...common, category: "incidents" });
    if (match.kind === "historical_decision") rows.push({ ...common, category: "decisions" });
    if (match.solution) rows.push({ ...common, category: "solutions" });
    if (match.historicalProject && match.historicalProject !== match.currentProject) rows.push({ ...common, category: "connections" });
    if (match.discoveredAt) rows.push({ ...common, category: "recent" });
  }

  const peopleByName = new Map<string, CatalogEntry>();
  for (const row of memories) {
    if (row.is_superseded) continue;
    const source = memorySource(row);
    const department = sample ? departments.get(row.project_id) : undefined;
    const common = { project: row.project_id, department, date: row.timestamp, evidence: [source] };
    if (row.memory_type === "decision" || row.memory_type === "solution") {
      rows.push({ ...common, id: row.memory_id, title: shorten(row.content), summary: row.content,
        category: row.memory_type === "decision" ? "decisions" : "solutions" });
    }
    for (const person of (row.entities || []).filter(({ entity_type }) => entity_type === "person")) {
      if (!source.documentId) continue;
      const key = JSON.stringify([person.normalized_name, row.project_id]);
      const previous = peopleByName.get(key);
      peopleByName.set(key, {
        ...common, id: key, title: person.name, category: "people",
        summary: "Referenced in cited organizational records.", evidence: uniqueSources([...(previous?.evidence || []), source]),
      });
    }
  }

  const indexedDocuments = new Map(documents.filter(({ ingestion }) => ingestion?.state === "indexed").map((document) => [document.id, document]));
  for (const source of evidenceByDocument.values()) {
    const document = source.documentId ? indexedDocuments.get(source.documentId) : undefined;
    rows.push({
      id: source.documentId || source.title, category: "documents", title: source.title, project: source.project,
      date: document?.created_at, department: source.project && sample ? departments.get(source.project) : undefined,
      summary: source.excerpt || "Cited by a historical discovery.", evidence: [source],
    });
  }
  rows.push(...peopleByName.values());
  return rows;
}

export function discoveryCounts(matches: DiscoveryMatch[] | null, memories: MemoryRecord[] | null) {
  const history = memories ? new Set(memories.filter((row) => row.memory_type === "problem" && !row.is_superseded)
    .map((row) => row.memory_id)).size : null;
  if (!matches) return [history, null, null, null] as const;
  return [
    history,
    new Set(matches.map(({ id }) => id)).size,
    new Set(matches.filter(({ historicalProject, currentProject }) => historicalProject && historicalProject !== currentProject)
      .map(({ historicalProject, currentProject }) => JSON.stringify([historicalProject, currentProject].sort()))).size,
    new Set(matches.filter(({ solution }) => solution).map(({ id }) => id)).size,
  ] as const;
}
