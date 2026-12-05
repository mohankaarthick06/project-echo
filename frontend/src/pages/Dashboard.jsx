import { lazy, Suspense, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity, ArrowRight, ArrowUpRight, BookOpen, CircleAlert, Compass,
  FileText, Network, RefreshCw, Sparkles, Upload,
} from "lucide-react";
import archiveArt from "../assets/echo-archive.webp";
import { fetchDashboardOverview } from "../api/dashboard";
import GraphPreview from "../components/dashboard/GraphPreview";
import {
  exampleDiscovery, exampleDocuments, exampleMemories, exampleRelationships,
} from "../components/dashboard/exampleData";
import { useScope } from "../context/ScopeContext";
import { formatShortDate } from "../utils/formatters";
import "./Dashboard.css";

const RetrievalChart = lazy(() => import("../components/dashboard/RetrievalChart"));
const number = new Intl.NumberFormat();
const METRICS = [
  { title: "Indexed documents", icon: FileText, color: "blue", note: "In your knowledge vault", to: "/documents" },
  { title: "Connected knowledge entities", icon: Network, color: "neutral", note: "Across your knowledge graph", to: "/graph" },
  { title: "Rediscovered historical solutions", icon: Compass, color: "coral", note: "From recent discovery alerts", to: "/discovery" },
];

function DiscoveryCard({ discovery, unavailable, sample }) {
  const source = discovery?.citations?.[0];
  const destination = sample ? "/discovery?example=checkout" : "/discovery";

  return (
    <section className="overview-discovery">
      <div className="overview-discovery-header">
        <span className="overview-metric-icon is-coral"><Compass size={18} strokeWidth={1.8} /></span>
        <h2>Forgotten Knowledge Discovery</h2>
      </div>
      {discovery ? (
        <>
          <div className="overview-match">
            <span>Similar historical issue</span>
            {Number.isFinite(discovery.relevance_score) && (
              <strong>{Math.round(discovery.relevance_score * 100)}% match</strong>
            )}
          </div>
          <h3>{discovery.historical_issue}</h3>
          <div className="overview-recommendation">
            <p><Sparkles size={14} /> Recommended solution</p>
            <div>{discovery.documented_solution}</div>
          </div>
          {source && <p className="overview-discovery-source" title={source.source_name}><BookOpen size={13} /> {source.source_name}</p>}
        </>
      ) : (
        <div className="overview-discovery-empty">
          <h3>{unavailable ? "Discovery alerts are unavailable" : "Find out how a similar issue was solved"}</h3>
          <p>Describe what your team is working through to search past incidents, resolutions, and lessons across authorized projects.</p>
        </div>
      )}
      <Link className="overview-discovery-action" to={destination}>
        {sample ? "Explore this example" : "Open discovery"} <ArrowRight size={15} />
      </Link>
    </section>
  );
}

function RecentActivity({ documents, memories, errors, sample }) {
  const [showProjectActivity, setShowProjectActivity] = useState(false);
  const items = showProjectActivity
    ? [...memories].sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp)).slice(0, 3)
    : documents.slice(0, 3);
  const unavailable = showProjectActivity ? errors?.memories : errors?.documents;

  return (
    <section className="echo-card overview-panel">
      <div className="overview-panel-header">
        <h2>Recent activity</h2>
        <Link className="overview-text-link" to={showProjectActivity ? "/memory" : "/documents"}>View all <ArrowUpRight size={14} /></Link>
      </div>
      <div className="overview-activity-controls" role="group" aria-label="Activity type">
        <button type="button" aria-pressed={!showProjectActivity} onClick={() => setShowProjectActivity(false)}>Document uploads</button>
        <button type="button" aria-pressed={showProjectActivity} onClick={() => setShowProjectActivity(true)}>Project activity</button>
      </div>
      {items.length ? (
        <ul className="overview-activity-list">
          {items.map((item) => {
            const Icon = showProjectActivity ? Activity : FileText;
            const title = showProjectActivity ? item.content : item.source_name;
            const date = showProjectActivity ? item.timestamp : item.created_at;
            const kind = showProjectActivity ? item.memory_type : item.knowledge_type;
            return (
              <li key={item.id || item.memory_id}>
                <span className="overview-file-icon"><Icon size={16} strokeWidth={1.8} /></span>
                <div><strong title={title}>{title}</strong><small>{kind?.replaceAll("_", " ") || "Document"}</small></div>
                {date && <time dateTime={date}>{formatShortDate(date)}</time>}
                {!showProjectActivity && (sample || item.ingestion?.state === "indexed") && <span className="overview-indexed">Indexed</span>}
              </li>
            );
          })}
        </ul>
      ) : (
        <div className="overview-empty"><Activity size={22} /><p>{unavailable
          ? "Activity is unavailable."
          : showProjectActivity ? "No project activity yet." : "No documents uploaded yet."}</p></div>
      )}
    </section>
  );
}

export default function Dashboard() {
  const { organizationId, projectId, principalId } = useScope();
  const scope = { organizationId, projectId, principalId };
  const scopeKey = JSON.stringify([organizationId, projectId, principalId]);
  const [result, setResult] = useState(null);
  const [refresh, setRefresh] = useState(0);
  const [view, setView] = useState(null);

  useEffect(() => {
    let current = true;
    fetchDashboardOverview({ organizationId, projectId, principalId }).then((data) => {
      if (current) setResult({ scopeKey, refresh, data });
    });
    return () => { current = false; };
  }, [organizationId, projectId, principalId, scopeKey, refresh]);

  const data = result?.scopeKey === scopeKey ? result.data : null;
  const loading = !result || result.scopeKey !== scopeKey || result.refresh !== refresh;
  const offlineDemo = organizationId === "org_demo" && projectId === "project_echo"
    && data?.errors?.documents && data.errors.stats && data.errors.memories && data.errors.relationships && data.errors.notifications;
  const sample = view?.scopeKey === scopeKey ? view.sample : Boolean(offlineDemo);
  const documents = sample ? exampleDocuments : data?.documents || [];
  const memories = sample ? exampleMemories : data?.memories || [];
  const relationships = sample ? exampleRelationships : data?.relationships || [];
  const solutions = (data?.notifications || []).filter((notice) => notice.documented_solution);
  const discovery = sample ? exampleDiscovery : solutions[0];
  const metrics = sample ? [1284, 3682, 48] : [
    data?.stats?.total_documents,
    data && !data.errors.relationships
      ? new Set(relationships.flatMap(({ source_id, target_id }) => [source_id, target_id]).filter(Boolean)).size
      : null,
    data && !data.errors.notifications ? new Set(solutions.map((notice) => notice.recommendation_ref || notice.id)).size : null,
  ];
  const unavailable = Boolean(data && Object.keys(data.errors).length);

  return (
    <div className="echo-overview">
      <div className="overview-heading">
        <p className="overview-page-title">Overview</p>
        <div className="overview-view-controls">
          {sample && <span className="overview-sample-label"><i /> Sample data</span>}
          <button type="button" className="echo-btn-secondary" onClick={() => setView({ scopeKey, sample: !sample })}>
            {sample ? "View live workspace" : "View sample data"}
          </button>
          {!sample && (
            <button type="button" className="echo-icon-button overview-refresh" disabled={loading}
              aria-label="Refresh overview" onClick={() => setRefresh((current) => current + 1)}>
              <RefreshCw size={16} className={loading ? "animate-spin" : ""} />
            </button>
          )}
        </div>
      </div>

      <section className="overview-hero">
        <div className="overview-hero-content">
          <h1>Your organization’s memory,<br className="overview-hero-break" /> <em>rediscovered.</em></h1>
          <p>Find the context behind decisions, connect what your teams know, and bring past solutions back into reach.</p>
          <div className="overview-hero-actions">
            <Link className="echo-btn-primary" to="/documents#upload"><Upload size={16} /> Upload documents</Link>
            <Link className="echo-btn-secondary" to="/chat"><Sparkles size={16} /> Ask AI a question</Link>
            <Link className="overview-hero-discover" to="/discovery"><Compass size={16} /> Discover solutions <ArrowRight size={14} /></Link>
          </div>
        </div>
        <img src={archiveArt} alt="" className="overview-hero-art" width={870} height={620} />
      </section>

      {!sample && unavailable && (
        <p className="overview-data-status" role="status"><CircleAlert size={16} /> Some workspace data is unavailable. Use Refresh overview to retry.</p>
      )}

      <div className="overview-metrics" aria-label="Workspace metrics">
        {METRICS.map(({ title, icon: Icon, color, note, to }, index) => (
          <Link key={title} to={to} className="echo-card overview-metric">
            <span className={`overview-metric-icon is-${color}`}><Icon size={19} strokeWidth={1.75} /></span>
            <div><h2>{title}</h2><strong>{metrics[index] == null ? "—" : number.format(metrics[index])}</strong><p>{note}</p></div>
            <ArrowUpRight className="overview-metric-arrow" size={15} />
          </Link>
        ))}
      </div>

      <div className="overview-grid">
        <Suspense fallback={<div className="echo-card overview-panel overview-retrieval" role="status">Loading retrieval activity?</div>}>
          <RetrievalChart scope={scope} sample={sample} />
        </Suspense>
        <DiscoveryCard discovery={discovery} unavailable={data?.errors?.notifications} sample={sample} />
        <RecentActivity documents={documents} memories={memories} errors={sample ? null : data?.errors} sample={sample} />
        <GraphPreview key={`${scopeKey}:${sample}`} relationships={relationships} unavailable={!sample && data?.errors?.relationships} />
      </div>
    </div>
  );
}
