import type { IndexedDocument, MemoryRecord, EvidenceSource } from "./types";

export function displayDate(value?: string) {
  if (!value) return "";
  const parsed = new Date(/^\d{4}-\d{2}-\d{2}$/.test(value) ? value + "T12:00:00" : value);
  return Number.isNaN(parsed.getTime()) ? "" : parsed.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

export function memorySource(record: MemoryRecord): EvidenceSource {
  return {
    title: record.source_name || record.source_document_id,
    documentId: record.source_document_id,
    chunkId: record.source_chunk_id,
    project: record.project_id,
    page: record.page_number,
  };
}

export function documentSource(record: IndexedDocument): EvidenceSource {
  return { title: record.source_name, documentId: record.id, project: record.project_id };
}

export function valuesFrom<T>(values: T[], read: (value: T) => string | undefined) {
  return Array.from(new Set(values.map(read).filter((value): value is string => Boolean(value)))).sort((a, b) => a.localeCompare(b));
}

export function withinDays(value: string | undefined, days: string) {
  if (!days) return true;
  const date = value ? Date.parse(value) : NaN;
  const cutoff = new Date();
  cutoff.setDate(cutoff.getDate() - Number(days));
  return Number.isFinite(date) && date >= cutoff.getTime();
}

export function uniqueSources(sources: EvidenceSource[]) {
  return [...new Map(sources.map((source) => [
    JSON.stringify([source.documentId || source.title, source.chunkId, source.page, source.project]), source,
  ])).values()];
}
