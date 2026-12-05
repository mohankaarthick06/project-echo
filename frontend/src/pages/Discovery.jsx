import { useState } from "react";
import {
  AlertCircle,
  Compass,
  FileText,
  Lightbulb,
  Loader2,
  Sparkles,
} from "lucide-react";
import { toast } from "sonner";
import { extractApiError, searchDiscovery } from "../api/discovery";
import { useScope } from "../context/ScopeContext";
import { EmptyState, ErrorState } from "../components/common/StateViews";
import { formatConfidence, formatDate } from "../utils/formatters";

export default function Discovery() {
  const { organizationId, projectId, principalId } = useScope();
  const [issueText, setIssueText] = useState("");
  const [targetProject, setTargetProject] = useState(projectId);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);

  const handleDiscover = async (e) => {
    e.preventDefault();
    const cleaned = issueText.trim();
    if (!cleaned) {
      toast.error("Please describe your current issue or problem.");
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const data = await searchDiscovery({
        organizationId,
        projectId: targetProject.trim() || projectId,
        text: cleaned,
        principalId,
      });
      setResult(data);
    } catch (err) {
      const msg = extractApiError(err, "Forgotten Knowledge Discovery failed");
      setError(msg);
      toast.error(msg);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="echo-card p-6">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-indigo-500/30 bg-indigo-500/15 text-indigo-300">
            <Compass className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-slate-100">
              Forgotten Knowledge Discovery
            </h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Describe a current engineering issue, blocker, or decision. Project Echo
              searches historical records across authorized projects and surfaces verified
              past incidents, solutions, and source citations.
            </p>
          </div>
        </div>

        <form onSubmit={handleDiscover} className="mt-5 space-y-4">
          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-300">
              Current Issue or Context
            </label>
            <textarea
              rows={4}
              value={issueText}
              onChange={(e) => setIssueText(e.target.value)}
              placeholder='e.g., "Our current project is facing a database migration table locking issue during checkout."'
              className="echo-input resize-y"
              disabled={loading}
            />
          </div>

          <div className="flex flex-wrap items-end justify-between gap-4">
            <div className="w-full sm:w-64">
              <label className="mb-1.5 block text-xs font-medium text-slate-300">
                Current Project ID
              </label>
              <input
                type="text"
                value={targetProject}
                onChange={(e) => setTargetProject(e.target.value)}
                className="echo-input py-1.5 text-xs"
                required
              />
            </div>
            <button type="submit" disabled={loading} className="echo-btn-primary">
              {loading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Discovering Knowledge...
                </>
              ) : (
                <>
                  <Sparkles className="h-4 w-4" />
                  Discover Knowledge
                </>
              )}
            </button>
          </div>
        </form>
      </div>

      {error && <ErrorState title="Discovery error" message={error} />}

      {result && (
        <div className="space-y-4">
          {result.unavailable_enrichments?.length > 0 && (
            <div className="flex items-center gap-2 rounded-lg border border-amber-500/30 bg-amber-500/5 px-4 py-2.5 text-xs text-amber-200">
              <AlertCircle className="h-4 w-4 shrink-0 text-amber-400" />
              <span>
                Unavailable enrichments:{" "}
                {result.unavailable_enrichments.join(", ")}
              </span>
            </div>
          )}

          {result.recommendations?.length === 0 ? (
            <EmptyState
              icon={Compass}
              title="No matching historical knowledge discovered"
              description="No verified cross-project historical incidents or solutions met the relevance threshold for this issue."
            />
          ) : (
            <div className="space-y-4">
              {result.recommendations.map((rec, idx) => (
                <div
                  key={`${rec.scope?.project_id}_${idx}`}
                  className="echo-card p-5 space-y-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="rounded-md border border-indigo-500/30 bg-indigo-500/15 px-2.5 py-0.5 text-[11px] font-medium capitalize text-indigo-200">
                        {rec.kind?.replace("_", " ")}
                      </span>
                      <span className="text-xs text-slate-400">
                        Related Project:{" "}
                        <span className="font-medium text-slate-200">
                          {rec.scope?.project_id}
                        </span>
                      </span>
                    </div>
                    <div className="flex items-center gap-3 text-xs">
                      {rec.timestamp && (
                        <span className="text-slate-400">
                          {formatDate(rec.timestamp)}
                        </span>
                      )}
                      <span className="rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 font-semibold text-emerald-300">
                        Relevance: {formatConfidence(rec.relevance_score)}
                      </span>
                    </div>
                  </div>

                  <div className="grid gap-4 md:grid-cols-2">
                    <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-3.5">
                      <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                        Historical Issue
                      </p>
                      <p className="mt-1.5 text-sm text-slate-100 leading-relaxed">
                        {rec.historical_issue}
                      </p>
                    </div>

                    <div className="rounded-lg border border-emerald-500/20 bg-emerald-500/5 p-3.5">
                      <p className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-emerald-300">
                        <Lightbulb className="h-3.5 w-3.5" />
                        Documented Solution / Decision
                      </p>
                      <p className="mt-1.5 text-sm text-slate-100 leading-relaxed">
                        {rec.documented_solution ||
                          "No explicit documented solution attached; inspect original source below."}
                      </p>
                    </div>
                  </div>

                  <div className="rounded-lg border border-indigo-500/20 bg-indigo-500/5 p-3.5 text-xs">
                    <p className="font-semibold text-indigo-300">
                      Why This Knowledge Is Relevant
                    </p>
                    <p className="mt-1 text-slate-200 leading-relaxed">
                      {rec.explanation}
                    </p>
                  </div>

                  {rec.citations?.length > 0 && (
                    <div className="flex flex-wrap gap-2 border-t border-slate-800 pt-3">
                      {rec.citations.map((cit, cIdx) => (
                        <div
                          key={`${cit.document_id}_${cit.chunk_id}_${cIdx}`}
                          className="inline-flex items-center gap-2 rounded-lg border border-slate-800 bg-slate-900/70 px-3 py-1.5 text-xs text-slate-300"
                        >
                          <FileText className="h-3.5 w-3.5 text-indigo-400" />
                          <span className="font-medium">{cit.source_name}</span>
                          {cit.page_number != null && (
                            <span className="text-slate-400">p.{cit.page_number}</span>
                          )}
                          <span className="text-[10px] text-slate-500">
                            ({cit.document_id})
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
