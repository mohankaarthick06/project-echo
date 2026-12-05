import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertCircle,
  ArrowRight,
  Compass,
  FileText,
  GitBranch,
  Lightbulb,
  RefreshCw,
} from "lucide-react";
import { fetchDashboardOverview } from "../api/dashboard";
import { extractApiError } from "../api/axios";
import { useScope } from "../context/ScopeContext";
import SummaryCards from "../components/dashboard/SummaryCards";
import { EmptyState, LoadingState, StatusBadge } from "../components/common/StateViews";
import { formatDate, formatShortDate } from "../utils/formatters";

const CHART_COLORS = ["#6366F1", "#3B82F6", "#10B981", "#F59E0B", "#EC4899", "#8B5CF6"];

export default function Dashboard() {
  const { organizationId, projectId, principalId } = useScope();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    const result = await fetchDashboardOverview({
      organizationId,
      projectId,
      principalId,
    });
    setData(result);
    setLoading(false);
  }, [organizationId, projectId, principalId]);

  useEffect(() => {
    load();
  }, [load]);

  const knowledgeTypeChartData = useMemo(() => {
    if (!data?.stats?.by_knowledge_type) return [];
    return Object.entries(data.stats.by_knowledge_type).map(([name, counts]) => ({
      name,
      documents: counts.documents || 0,
      chunks: counts.chunks || 0,
    }));
  }, [data]);

  const memoryTrendData = useMemo(() => {
    if (!data?.memories?.length) return [];
    const grouped = {};
    for (const mem of data.memories) {
      const label = formatShortDate(mem.timestamp);
      grouped[label] = (grouped[label] || 0) + 1;
    }
    return Object.entries(grouped).map(([date, count]) => ({ date, count }));
  }, [data]);

  const memoryDistributionData = useMemo(() => {
    if (!data?.memories?.length) return [];
    const counts = {};
    for (const mem of data.memories) {
      counts[mem.memory_type] = (counts[mem.memory_type] || 0) + 1;
    }
    return Object.entries(counts).map(([name, value]) => ({ name, value }));
  }, [data]);

  if (loading) {
    return <LoadingState label="Fetching live organizational telemetry..." />;
  }

  const docs = data?.documents || [];
  const memories = data?.memories || [];
  const decisions = memories.filter((m) => m.memory_type === "decision");
  const relationships = data?.relationships || [];
  const notifications = data?.notifications || [];
  const errorEntries = Object.entries(data?.errors || {});

  const totalDocuments = data?.stats ? data.stats.total_documents : docs.length;
  const totalConnections = relationships.length + notifications.length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-xs text-slate-400">
            Active scope:{" "}
            <span className="font-medium text-slate-200">
              {organizationId} / {projectId}
            </span>
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge
            status={data?.backendReady ? "ready" : "degraded"}
            label={data?.backendReady ? "Backend Ready" : "Backend Degraded"}
          />
          {data?.ragHealth && (
            <StatusBadge
              status={data.ragHealth.adaption_configured ? "ok" : "degraded"}
              label={
                data.ragHealth.adaption_configured
                  ? `Adaption: ${data.ragHealth.adaption_model}`
                  : "Adaption Unconfigured"
              }
            />
          )}
          <button type="button" onClick={load} className="echo-btn-secondary py-1.5 text-xs">
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>
      </div>

      {errorEntries.length > 0 && (
        <div className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-4 text-xs text-amber-200">
          <div className="flex items-start gap-2.5">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
            <div>
              <p className="font-semibold">Some backend subsystems reported errors</p>
              <ul className="mt-1 list-disc space-y-0.5 pl-4 text-amber-300/90">
                {errorEntries.map(([key, err]) => (
                  <li key={key}>
                    <span className="font-medium capitalize">{key}:</span>{" "}
                    {extractApiError(err)}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      )}

      <SummaryCards
        totalDocuments={data?.errors?.documents && !data?.stats ? null : totalDocuments}
        totalMemories={data?.errors?.memories ? null : memories.length}
        totalDecisions={data?.errors?.memories ? null : decisions.length}
        totalConnections={
          data?.errors?.relationships && data?.errors?.notifications
            ? null
            : totalConnections
        }
      />

      {/* Analytics */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="echo-card p-5">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-slate-100">
                Document Ingestion & Knowledge Distribution
              </h2>
              <p className="text-xs text-slate-400">
                Indexed documents and chunks by knowledge type
              </p>
            </div>
            <Link to="/documents" className="text-xs text-indigo-400 hover:text-indigo-300">
              Manage Docs
            </Link>
          </div>
          {knowledgeTypeChartData.length === 0 ? (
            <EmptyState
              icon={FileText}
              title="No indexed documents yet"
              description="Upload PDF, DOCX, or PPTX documents or load the demo corpus in Documents to view ingestion distribution."
            />
          ) : (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={knowledgeTypeChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                  <XAxis dataKey="name" stroke="#94A3B8" fontSize={11} />
                  <YAxis stroke="#94A3B8" fontSize={11} allowDecimals={false} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0F1624",
                      borderColor: "#334155",
                      borderRadius: "8px",
                      fontSize: "12px",
                    }}
                  />
                  <Bar dataKey="documents" name="Documents" fill="#6366F1" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="chunks" name="Chunks" fill="#3B82F6" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="echo-card p-5">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-slate-100">
                Organizational Memory Breakdown
              </h2>
              <p className="text-xs text-slate-400">
                Extracted records by category & extraction trend
              </p>
            </div>
            <Link to="/memory" className="text-xs text-indigo-400 hover:text-indigo-300">
              Explore Memory
            </Link>
          </div>
          {memoryDistributionData.length === 0 ? (
            <EmptyState
              icon={Lightbulb}
              title="No extracted memory records"
              description="Extract organizational memories from ingested chunks to track decisions, issues, and solutions."
            />
          ) : (
            <div className="grid h-64 grid-cols-1 items-center gap-4 sm:grid-cols-2">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={memoryDistributionData}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    innerRadius={45}
                    outerRadius={75}
                    paddingAngle={2}
                  >
                    {memoryDistributionData.map((entry, idx) => (
                      <Cell key={entry.name} fill={CHART_COLORS[idx % CHART_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0F1624",
                      borderColor: "#334155",
                      borderRadius: "8px",
                      fontSize: "12px",
                    }}
                  />
                </PieChart>
              </ResponsiveContainer>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={memoryTrendData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                  <XAxis dataKey="date" stroke="#94A3B8" fontSize={11} />
                  <YAxis stroke="#94A3B8" fontSize={11} allowDecimals={false} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0F1624",
                      borderColor: "#334155",
                      borderRadius: "8px",
                      fontSize: "12px",
                    }}
                  />
                  <Bar dataKey="count" name="Records" fill="#10B981" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      {/* Recent Activity */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="echo-card p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-100">
              Recent Uploaded Documents
            </h2>
            <Link
              to="/documents"
              className="inline-flex items-center gap-1 text-xs text-indigo-400 hover:text-indigo-300"
            >
              View all <ArrowRight className="h-3 w-3" />
            </Link>
          </div>
          {docs.length === 0 ? (
            <p className="py-6 text-center text-xs text-slate-400">
              No uploaded documents found for this scope.
            </p>
          ) : (
            <ul className="divide-y divide-slate-800/80">
              {docs.slice(0, 5).map((doc) => (
                <li key={doc.id} className="flex items-center justify-between gap-3 py-2.5">
                  <div className="min-w-0">
                    <p className="truncate text-xs font-medium text-slate-200">
                      {doc.source_name}
                    </p>
                    <p className="text-[11px] text-slate-400">
                      {doc.knowledge_type} • {formatDate(doc.created_at)}
                    </p>
                  </div>
                  <StatusBadge status={doc.ingestion?.state} />
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="echo-card p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-100">
              Recent Decisions & Historical Discoveries
            </h2>
            <Link
              to="/decisions"
              className="inline-flex items-center gap-1 text-xs text-indigo-400 hover:text-indigo-300"
            >
              Insights <ArrowRight className="h-3 w-3" />
            </Link>
          </div>
          {decisions.length === 0 && notifications.length === 0 && relationships.length === 0 ? (
            <p className="py-6 text-center text-xs text-slate-400">
              No extracted decisions, graph edges, or discovery alerts recorded yet.
            </p>
          ) : (
            <div className="space-y-2.5 text-xs">
              {decisions.slice(0, 3).map((d) => (
                <div
                  key={d.memory_id}
                  className="rounded-lg border border-slate-800 bg-slate-900/60 p-2.5"
                >
                  <div className="flex items-center gap-2 text-[11px] text-indigo-300">
                    <Lightbulb className="h-3.5 w-3.5" />
                    <span>Decision • {formatDate(d.timestamp)}</span>
                  </div>
                  <p className="mt-1 line-clamp-2 text-slate-200">{d.content}</p>
                </div>
              ))}
              {notifications.slice(0, 2).map((n) => (
                <div
                  key={n.id}
                  className="rounded-lg border border-slate-800 bg-slate-900/60 p-2.5"
                >
                  <div className="flex items-center gap-2 text-[11px] text-emerald-300">
                    <Compass className="h-3.5 w-3.5" />
                    <span>Discovered {n.kind}</span>
                  </div>
                  <p className="mt-1 line-clamp-2 text-slate-200">{n.explanation}</p>
                </div>
              ))}
              {relationships.slice(0, 2).map((rel) => (
                <div
                  key={rel.relationship_id}
                  className="rounded-lg border border-slate-800 bg-slate-900/60 p-2.5"
                >
                  <div className="flex items-center gap-2 text-[11px] text-blue-300">
                    <GitBranch className="h-3.5 w-3.5" />
                    <span>{rel.relationship_type}</span>
                  </div>
                  <p className="mt-1 truncate text-slate-300">
                    {rel.source_id} → {rel.target_id}
                  </p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
