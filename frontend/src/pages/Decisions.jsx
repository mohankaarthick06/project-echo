import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  FileText,
  Lightbulb,
  RefreshCw,
} from "lucide-react";
import { toast } from "sonner";
import { extractApiError, listMemories } from "../api/memory";
import { getConflicts, getDecisionLookup } from "../api/graph";
import { useScope } from "../context/ScopeContext";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  StatusBadge,
} from "../components/common/StateViews";
import { formatConfidence, formatDate } from "../utils/formatters";

export default function Decisions() {
  const { organizationId, projectId } = useScope();
  const [decisions, setDecisions] = useState([]);
  const [conflicts, setConflicts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [selectedDetail, setSelectedDetail] = useState(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [decisionItems, conflictItems] = await Promise.all([
        listMemories({ organizationId, projectId, memoryType: "decision" }),
        getConflicts({ organizationId, projectId }),
      ]);
      setDecisions(decisionItems);
      setConflicts(conflictItems);
    } catch (err) {
      setError(extractApiError(err, "Failed to load decisions and conflicts"));
    } finally {
      setLoading(false);
    }
  }, [organizationId, projectId]);

  useEffect(() => {
    load();
  }, [load]);

  const handleSelectDecision = async (memoryId) => {
    setLoadingDetail(true);
    try {
      const detail = await getDecisionLookup({ memoryId, organizationId });
      setSelectedDetail(detail);
    } catch (err) {
      toast.error(extractApiError(err, "Failed to load decision intelligence"));
    } finally {
      setLoadingDetail(false);
    }
  };

  if (loading) {
    return <LoadingState label="Loading decision intelligence and conflicts..." />;
  }

  if (error) {
    return <ErrorState message={error} onRetry={load} />;
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <p className="text-xs text-slate-400">
          Decision history and conflict detection for{" "}
          <span className="font-medium text-slate-200">
            {organizationId} / {projectId}
          </span>
        </p>
        <button type="button" onClick={load} className="echo-btn-secondary py-1.5 text-xs">
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {/* Conflicting Decisions Panel */}
      <div className="echo-card p-5">
        <div className="mb-3 flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 text-amber-400" />
          <h2 className="text-sm font-semibold text-slate-100">
            Detected Conflicts ({conflicts.length})
          </h2>
        </div>

        {conflicts.length === 0 ? (
          <p className="text-xs text-slate-400">
            No conflicting decisions or contradictory memories detected in this project.
          </p>
        ) : (
          <div className="grid gap-3 md:grid-cols-2">
            {conflicts.map((conflict) => (
              <div
                key={conflict.conflict_id}
                className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3.5 text-xs"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-amber-200">
                    {conflict.conflict_type}
                  </span>
                  <StatusBadge status={conflict.status} label="Review Required" />
                </div>
                <p className="mt-2 text-slate-200">{conflict.explanation}</p>
                <p className="mt-2 text-[11px] text-slate-400">
                  Memory IDs: {conflict.memory_ids.join(", ")}
                </p>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Extracted Decisions & Details */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="space-y-3 lg:col-span-7">
          <h2 className="text-sm font-semibold text-slate-100">
            Extracted Decisions ({decisions.length})
          </h2>
          {decisions.length === 0 ? (
            <EmptyState
              icon={Lightbulb}
              title="No decisions extracted yet"
              description="Decisions extracted from documents and meetings will appear here with supporting provenance."
            />
          ) : (
            decisions.map((dec) => (
              <button
                key={dec.memory_id}
                type="button"
                onClick={() => handleSelectDecision(dec.memory_id)}
                className={`echo-card w-full p-4 text-left transition hover:border-indigo-500/40 ${
                  selectedDetail?.memory_id === dec.memory_id
                    ? "border-indigo-500/60"
                    : ""
                }`}
              >
                <div className="flex items-center justify-between text-[11px] text-slate-400">
                  <span>
                    v{dec.version} •{" "}
                    {dec.is_superseded ? "Superseded" : "Active Decision"}
                  </span>
                  <span>
                    Confidence {formatConfidence(dec.confidence)} •{" "}
                    {formatDate(dec.timestamp)}
                  </span>
                </div>
                <p className="mt-2 text-sm text-slate-100">{dec.content}</p>
                <p className="mt-2 inline-flex items-center gap-1.5 text-[11px] text-slate-400">
                  <FileText className="h-3 w-3" />
                  {dec.source_name || dec.source_document_id}
                </p>
              </button>
            ))
          )}
        </div>

        <div className="echo-card h-fit p-5 lg:col-span-5">
          <h2 className="text-sm font-semibold text-slate-100">
            Decision Intelligence Detail
          </h2>
          {loadingDetail ? (
            <p className="mt-3 text-xs text-slate-400">Loading details...</p>
          ) : !selectedDetail ? (
            <p className="mt-3 text-xs text-slate-400">
              Select a decision on the left to inspect its reasoning, source
              document, and related memory IDs.
            </p>
          ) : (
            <div className="mt-4 space-y-3 text-xs">
              <p className="text-sm font-medium text-slate-100">
                {selectedDetail.content}
              </p>
              {selectedDetail.reasoning && (
                <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-3">
                  <p className="font-semibold text-slate-300">Documented Reasoning</p>
                  <p className="mt-1 text-slate-400">{selectedDetail.reasoning}</p>
                </div>
              )}
              <div className="space-y-1 rounded-lg border border-slate-800 bg-slate-900/40 p-3 text-slate-300">
                <p>
                  <span className="text-slate-400">Decision ID:</span>{" "}
                  {selectedDetail.memory_id}
                </p>
                <p>
                  <span className="text-slate-400">Source Document:</span>{" "}
                  {selectedDetail.source_document_id}
                </p>
                <p>
                  <span className="text-slate-400">Source Chunk:</span>{" "}
                  {selectedDetail.source_chunk_id}
                </p>
                <p>
                  <span className="text-slate-400">Timestamp:</span>{" "}
                  {formatDate(selectedDetail.timestamp)}
                </p>
                {selectedDetail.related_memory_ids?.length > 0 && (
                  <p>
                    <span className="text-slate-400">Related Memories:</span>{" "}
                    {selectedDetail.related_memory_ids.join(", ")}
                  </p>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
