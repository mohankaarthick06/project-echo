import { useCallback, useEffect, useState } from "react";
import { Activity, RefreshCw, Save, ShieldCheck } from "lucide-react";
import { toast } from "sonner";
import { API_BASE_URL } from "../api/axios";
import { fetchSystemHealth } from "../api/dashboard";
import { useScope } from "../context/ScopeContext";
import { StatusBadge } from "../components/common/StateViews";

export default function Settings() {
  const { organizationId, projectId, principalId, updateScope } = useScope();
  const [formOrg, setFormOrg] = useState(organizationId);
  const [formProject, setFormProject] = useState(projectId);
  const [formPrincipal, setFormPrincipal] = useState(principalId);
  const [health, setHealth] = useState(null);
  const [checking, setChecking] = useState(false);
  const vectorAvailable = health?.rag?.details?.vector_available ?? health?.rag?.qdrant_available;

  const checkHealth = useCallback(async () => {
    setChecking(true);
    const res = await fetchSystemHealth();
    setHealth(res);
    setChecking(false);
  }, []);

  useEffect(() => {
    checkHealth();
  }, [checkHealth]);

  const handleSave = (e) => {
    e.preventDefault();
    updateScope({
      organizationId: formOrg,
      projectId: formProject,
      principalId: formPrincipal,
    });
    toast.success("Workspace preferences saved");
  };

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      {/* Organization & Profile Preferences */}
      <form onSubmit={handleSave} className="echo-card p-6 space-y-4">
        <div className="flex items-center gap-2 border-b border-slate-200 pb-3">
          <ShieldCheck className="h-4 w-4 text-echo-accent" />
          <h2 className="text-sm font-semibold text-slate-900">
            Organization, Project & Profile Preferences
          </h2>
        </div>

        <div>
          <label className="mb-1 block text-xs text-slate-700">
            Organization ID
          </label>
          <input
            type="text"
            value={formOrg}
            onChange={(e) => setFormOrg(e.target.value)}
            pattern="[A-Za-z0-9_\-]+" maxLength={64}
            className="echo-input"
            required
          />
        </div>

        <div>
          <label className="mb-1 block text-xs text-slate-700">Project ID</label>
          <input
            type="text"
            value={formProject}
            onChange={(e) => setFormProject(e.target.value)}
            pattern="[A-Za-z0-9_\-]+" maxLength={64}
            className="echo-input"
            required
          />
        </div>

        <div>
          <label className="mb-1 block text-xs text-slate-700">
            Principal ID (Dev Auth Header `X-Principal-ID`)
          </label>
          <input
            type="text"
            value={formPrincipal}
            onChange={(e) => setFormPrincipal(e.target.value)}
            className="echo-input"
            required
          />
          <p className="mt-1 text-[11px] text-slate-500">
            Used for development-only Discovery authorization; never stores API secrets.
          </p>
        </div>

        <button type="submit" className="echo-btn-primary">
          <Save className="h-4 w-4" />
          Save Preferences
        </button>
      </form>

      {/* API Connection Status & Application Info */}
      <div className="echo-card p-6 space-y-4">
        <div className="flex items-center justify-between border-b border-slate-200 pb-3">
          <div className="flex items-center gap-2">
            <Activity className="h-4 w-4 text-emerald-800" />
            <h2 className="text-sm font-semibold text-slate-900">
              API Connection & Platform Diagnostics
            </h2>
          </div>
          <button
            type="button"
            onClick={checkHealth}
            disabled={checking}
            className="echo-btn-secondary py-1 text-xs"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${checking ? "animate-spin" : ""}`} />
            Recheck
          </button>
        </div>

        <dl className="space-y-3 text-xs">
          <div className="flex items-center justify-between">
            <dt className="text-slate-600">Backend Base URL</dt>
            <dd className="font-mono text-slate-800">{API_BASE_URL}</dd>
          </div>
          <div className="flex items-center justify-between">
            <dt className="text-slate-600">API Liveness (`/health`)</dt>
            <dd>
              <StatusBadge status={health?.live?.status || "failed"} />
            </dd>
          </div>
          <div className="flex items-center justify-between">
            <dt className="text-slate-600">Database & Vector Store (`/health/ready`)</dt>
            <dd>
              <StatusBadge status={health?.ready?.status || "degraded"} />
            </dd>
          </div>
          <div className="flex items-center justify-between">
            <dt className="text-slate-600">LLM Provider</dt>
            <dd className="text-slate-800">
              {health?.rag?.llm_provider || "adaption"}{" "}
              <StatusBadge
                status={health?.rag?.adaption_configured ? "ok" : "degraded"}
                label={health?.rag?.adaption_configured ? "Configured" : "Unconfigured"}
              />
            </dd>
          </div>
          <div className="flex items-center justify-between">
            <dt className="text-slate-600">Adaption Model</dt>
            <dd className="font-mono text-slate-800">
              {health?.rag?.adaption_model || "Not configured in backend .env"}
            </dd>
          </div>
          <div className="flex items-center justify-between">
            <dt className="text-slate-600">Canonical Embedding Model</dt>
            <dd className="font-mono text-slate-800">
              {health?.rag?.embedding_model || "sentence-transformers/all-MiniLM-L6-v2"} (
              {health?.rag?.embedding_dimension || 384}d)
            </dd>
          </div>
          <div className="flex items-center justify-between">
            <dt className="text-slate-600">Reranker Model</dt>
            <dd className="font-mono text-slate-800">
              {health?.rag?.reranker_model || "BAAI/bge-reranker-v2-m3"}
            </dd>
          </div>
          <div className="flex items-center justify-between">
            <dt className="text-slate-600">{health?.rag?.details?.vector_backend === "faiss" ? "Local vector collection" : "Qdrant Collection"}</dt>
            <dd className="font-mono text-slate-800">
              {health?.rag?.details?.qdrant_collection || "echo_chunks"}{" "}
              <StatusBadge
                status={vectorAvailable ? "ok" : "degraded"}
                label={vectorAvailable ? "Reachable" : "Unavailable"}
              />
            </dd>
          </div>
        </dl>
      </div>
    </div>
  );
}
