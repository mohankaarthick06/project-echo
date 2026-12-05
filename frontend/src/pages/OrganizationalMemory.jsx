import { useCallback, useEffect, useMemo, useState } from "react";
import {
  BrainCircuit,
  Calendar,
  FileText,
  History,
  RefreshCw,
  Search,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { extractApiError, getMemoryHistory, listMemories } from "../api/memory";
import { useScope } from "../context/ScopeContext";
import { EmptyState, ErrorState, LoadingState } from "../components/common/StateViews";
import {
  formatConfidence,
  formatDate,
  getMemoryTypeBadge,
} from "../utils/formatters";

const MEMORY_TYPES = [
  { value: "", label: "All Types" },
  { value: "decision", label: "Decisions" },
  { value: "discussion", label: "Discussions" },
  { value: "event", label: "Events" },
  { value: "project_update", label: "Project Updates" },
  { value: "problem", label: "Issues" },
  { value: "solution", label: "Solutions" },
  { value: "action_item", label: "Action Items" },
  { value: "lesson_learned", label: "Lessons Learned" },
];

export default function OrganizationalMemory({ issuesOnly = false }) {
  const { organizationId, projectId, globalSearch } = useScope();
  const memoryTypes = issuesOnly
    ? MEMORY_TYPES.filter(({ value }) => ["problem", "solution", "action_item"].includes(value))
    : MEMORY_TYPES;

  const [memories, setMemories] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const [memoryType, setMemoryType] = useState(issuesOnly ? "problem" : "");
  const [projectFilter, setProjectFilter] = useState(projectId);
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [searchTerm, setSearchTerm] = useState(issuesOnly ? "" : globalSearch);

  const [selectedMemory, setSelectedMemory] = useState(null);
  const [historyVersions, setHistoryVersions] = useState([]);
  const [loadingHistory, setLoadingHistory] = useState(false);

  useEffect(() => {
    setProjectFilter(projectId);
  }, [projectId]);

  useEffect(() => {
    if (!issuesOnly) setSearchTerm(globalSearch);
  }, [globalSearch, issuesOnly]);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const items = await listMemories({
        organizationId,
        projectId: projectFilter.trim() || null,
        memoryType: memoryType || null,
        startDate: startDate ? new Date(startDate).toISOString() : null,
        endDate: endDate ? new Date(`${endDate}T23:59:59`).toISOString() : null,
      });
      setMemories(items);
    } catch (err) {
      setError(extractApiError(err, "Failed to load organizational memory"));
    } finally {
      setLoading(false);
    }
  }, [organizationId, projectFilter, memoryType, startDate, endDate]);

  useEffect(() => {
    load();
  }, [load]);

  const filteredMemories = useMemo(() => {
    if (!searchTerm.trim()) return memories;
    const q = searchTerm.toLowerCase();
    return memories.filter(
      (m) =>
        m.content.toLowerCase().includes(q) ||
        (m.source_name || "").toLowerCase().includes(q) ||
        m.entities?.some((e) => e.name.toLowerCase().includes(q))
    );
  }, [memories, searchTerm]);

  const handleOpenDetail = async (mem) => {
    setSelectedMemory(mem);
    setHistoryVersions([]);
    setLoadingHistory(true);
    try {
      const res = await getMemoryHistory({
        memoryId: mem.memory_id,
        organizationId,
      });
      setHistoryVersions(res.versions || []);
    } catch (err) {
      toast.error(extractApiError(err, "Could not load version history"));
    } finally {
      setLoadingHistory(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="echo-card p-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <div className="relative lg:col-span-2">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
            <input
              type="search"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Search content, entities, source..."
              className="echo-input pl-9 py-1.5 text-xs"
            />
          </div>

          <select
            value={memoryType}
            onChange={(e) => setMemoryType(e.target.value)}
            className="echo-input py-1.5 text-xs"
          >
            {memoryTypes.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>

          <input
            type="text"
            value={projectFilter}
            onChange={(e) => setProjectFilter(e.target.value)}
            placeholder="Project ID (optional)"
            className="echo-input py-1.5 text-xs"
          />

          <div className="flex items-center gap-2">
            <button type="button" onClick={load} className="echo-btn-secondary w-full py-1.5 text-xs">
              <RefreshCw className="h-3.5 w-3.5" />
              Apply Filters
            </button>
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-slate-600">
          <div className="flex items-center gap-2">
            <Calendar className="h-3.5 w-3.5" />
            <span>From:</span>
            <input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="echo-input w-auto py-1 text-xs"
            />
          </div>
          <div className="flex items-center gap-2">
            <span>To:</span>
            <input
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="echo-input w-auto py-1 text-xs"
            />
          </div>
        </div>
      </div>

      {loading ? (
        <LoadingState label="Loading organizational memories..." />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : filteredMemories.length === 0 ? (
        <EmptyState
          icon={BrainCircuit}
          title="No organizational memory records found"
          description="Extract memories from ingested documents via POST /api/v1/memory/extract or relax your filters."
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {filteredMemories.map((mem) => (
            <button
              key={`${mem.memory_id}_v${mem.version}`}
              type="button"
              onClick={() => handleOpenDetail(mem)}
              className="echo-card p-4 text-left transition hover:border-[#BCD0E2]"
            >
              <div className="flex items-center justify-between gap-2">
                <span
                  className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-medium capitalize ${getMemoryTypeBadge(
                    mem.memory_type
                  )}`}
                >
                  {mem.memory_type.replace("_", " ")}
                </span>
                <span className="text-[11px] text-slate-600">
                  Confidence {formatConfidence(mem.confidence)} • v{mem.version}
                </span>
              </div>

              <p className="mt-2.5 line-clamp-3 text-sm text-slate-900 leading-relaxed">
                {mem.content}
              </p>

              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 pt-2.5 text-[11px] text-slate-600">
                <span className="inline-flex items-center gap-1 truncate">
                  <FileText className="h-3 w-3 shrink-0" />
                  {mem.source_name || mem.source_document_id}
                  {mem.page_number != null ? ` (p.${mem.page_number})` : ""}
                </span>
                <span>{formatDate(mem.timestamp)}</span>
              </div>
            </button>
          ))}
        </div>
      )}

      {selectedMemory && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
          <div className="echo-card max-h-[85vh] w-full max-w-2xl overflow-y-auto p-6">
            <div className="flex items-start justify-between border-b border-slate-200 pb-3">
              <div>
                <span
                  className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-medium capitalize ${getMemoryTypeBadge(
                    selectedMemory.memory_type
                  )}`}
                >
                  {selectedMemory.memory_type.replace("_", " ")}
                </span>
                <h3 className="mt-2 text-sm font-semibold text-slate-900">
                  {selectedMemory.memory_id}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setSelectedMemory(null)}
                className="rounded p-1 text-slate-600 hover:bg-slate-100 hover:text-echo-accent"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="mt-4 space-y-4 text-xs">
              <p className="text-sm text-slate-900 leading-relaxed">
                {selectedMemory.content}
              </p>

              {selectedMemory.reasoning && (
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                  <p className="font-semibold text-slate-700">Reasoning</p>
                  <p className="mt-1 text-slate-600">{selectedMemory.reasoning}</p>
                </div>
              )}

              <div className="grid grid-cols-2 gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3 text-slate-700">
                <div>
                  <span className="text-slate-600">Source Document: </span>
                  {selectedMemory.source_name || selectedMemory.source_document_id}
                </div>
                <div>
                  <span className="text-slate-600">Source Chunk: </span>
                  {selectedMemory.source_chunk_id}
                </div>
                <div>
                  <span className="text-slate-600">Project: </span>
                  {selectedMemory.project_id}
                </div>
                <div>
                  <span className="text-slate-600">Confidence: </span>
                  {formatConfidence(selectedMemory.confidence)}
                </div>
              </div>

              {selectedMemory.entities?.length > 0 && (
                <div>
                  <p className="mb-2 font-semibold text-slate-700">Linked Entities</p>
                  <div className="flex flex-wrap gap-2">
                    {selectedMemory.entities.map((e) => (
                      <span
                        key={e.entity_id}
                        className="rounded-md border border-slate-200 bg-slate-100 px-2.5 py-1 text-[11px] text-slate-800"
                      >
                        {e.name} <span className="text-slate-600">({e.entity_type})</span>
                      </span>
                    ))}
                  </div>
                </div>
              )}

              <div>
                <p className="mb-2 inline-flex items-center gap-1.5 font-semibold text-slate-700">
                  <History className="h-3.5 w-3.5" />
                  Version History
                </p>
                {loadingHistory ? (
                  <p className="text-slate-600">Loading history...</p>
                ) : historyVersions.length === 0 ? (
                  <p className="text-slate-600">Single version recorded.</p>
                ) : (
                  <ul className="space-y-2">
                    {historyVersions.map((ver) => (
                      <li
                        key={`${ver.memory_id}_${ver.version}`}
                        className="rounded-lg border border-slate-200 bg-slate-50 p-2.5"
                      >
                        <div className="flex justify-between text-[11px] text-slate-600">
                          <span>Version {ver.version}</span>
                          <span>{formatDate(ver.timestamp)}</span>
                        </div>
                        <p className="mt-1 text-slate-800">{ver.content}</p>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
