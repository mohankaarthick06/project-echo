import { ArrowUpRight, CircleDot, Eye, GitBranch, Globe, PanelRightOpen, RefreshCw, Search, SlidersHorizontal, Sparkles } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { extractApiError, extractRelationships } from "../api/graph";
import { requestGraph } from "../api/knowledge";
import { EvidenceList } from "../components/discovery/DiscoveryComparison";
import GraphCanvas from "../components/graph/GraphCanvas";
import NodeDetailsPanel from "../components/graph/NodeDetailsPanel";
import EvidenceDialog from "../components/ui/EvidenceDialog";
import { KnowledgeMode, KnowledgeSkeleton, KnowledgeState } from "../components/ui/KnowledgeStates";
import { useScope } from "../context/ScopeContext";
import { valuesFrom } from "../features/knowledge/format";
import { buildKnowledgeNetwork, categoryKeys, demoNetwork, filterNetwork, findGraphNode, graphCategories } from "../features/knowledge/graph";
import type { GraphCategory, KnowledgeNetwork, KnowledgeNode } from "../features/knowledge/graph";
import type { EvidenceSource, WorkspaceScope } from "../features/knowledge/types";
import "./Knowledge.css";

const emptyNetwork: KnowledgeNetwork = { nodes: [], edges: [] };

function GraphWorkspace({ scope, example, entity }: { scope: WorkspaceScope; example: boolean; entity: string }) {
  const [view, setView] = useState<boolean | null>(example ? true : null);
  const [live, setLive] = useState<KnowledgeNetwork>(emptyNetwork);
  const [loading, setLoading] = useState(true);
  const [extracting, setExtracting] = useState(false);
  const [error, setError] = useState("");
  const [partial, setPartial] = useState(false);
  const [selectedId, setSelectedId] = useState("");
  const [query, setQuery] = useState("");
  const [project, setProject] = useState("");
  const [department, setDepartment] = useState("");
  const [date, setDate] = useState("");
  const [categories, setCategories] = useState(() => new Set(categoryKeys));
  const [showLabels, setShowLabels] = useState(false);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [mode, setMode] = useState<"global" | "local">("global");
  const [seeds, setSeeds] = useState(new Set<string>());
  const [inspectorOpen, setInspectorOpen] = useState(true);
  const [source, setSource] = useState<EvidenceSource | null>(null);
  const loadId = useRef(0);
  const initializedRoute = useRef("");
  const sample = view ?? (!live.nodes.length && scope.organizationId === "org_demo" && scope.projectId === "project_echo");
  const network = sample ? demoNetwork : live;

  const reload = useCallback(async () => {
    const request = ++loadId.current;
    setLoading(true);
    setError("");
    try {
      const data = await requestGraph(scope);
      if (loadId.current !== request) return;
      setLive(buildKnowledgeNetwork(data.relationships, data.memories, data.documents));
      setPartial(data.partial);
    } catch (problem) {
      if (loadId.current === request) setError(extractApiError(problem, "Could not load the knowledge graph"));
    } finally {
      if (loadId.current === request) setLoading(false);
    }
  }, [scope]);

  useEffect(() => {
    void reload();
    return () => { loadId.current++; };
  }, [reload]);

  useEffect(() => {
    if (!entity || !network.nodes.length || initializedRoute.current === entity) return;
    const match = network.nodes.find((node) => node.id === entity)
      || network.nodes.find((node) => node.title.toLowerCase() === entity.toLowerCase())
      || network.nodes.find((node) => findGraphNode(node, entity));
    if (match) {
      initializedRoute.current = entity;
      setSelectedId(match.id);
      setMode("local");
      setSeeds(new Set([match.id]));
    } else if (!loading) {
      initializedRoute.current = entity;
      setQuery(entity);
    }
  }, [entity, loading, network.nodes]);

  const byId = useMemo(() => new Map(network.nodes.map((node) => [node.id, node])), [network]);
  const projectChoices = useMemo(() => Array.from(new Set(network.nodes.flatMap((node) => node.projects))).sort(), [network]);
  const departmentChoices = useMemo(() => valuesFrom(network.nodes, (node) => node.department), [network]);
  const eligible = useMemo(() => filterNetwork(network, categories, project, department, date, null), [network, categories, project, department, date]);
  const matches = useMemo(() => query.trim() ? eligible.nodes.filter((node) => findGraphNode(node, query)) : eligible.nodes, [eligible.nodes, query]);
  const highlighted = useMemo(() => new Set(query.trim() ? matches.map(({ id }) => id) : []), [matches, query]);
  const selected = eligible.nodes.find(({ id }) => id === selectedId) || (!selectedId && sample && !query
    ? eligible.nodes.find(({ id }) => id === "sample-timeout") : undefined);
  const visible = useMemo(() => mode === "local" ? filterNetwork(eligible, categories, project, department, date, seeds) : eligible,
    [categories, date, department, eligible, mode, project, seeds]);

  function selectNode(id: string) {
    if (!byId.has(id)) return;
    setSelectedId(id);
    setInspectorOpen(true);
    if (mode === "local") setSeeds((current) => current.has(id) ? current : new Set([...current, id]));
  }

  function expandNode(id: string) {
    if (!id) return;
    setSelectedId(id);
    setInspectorOpen(true);
    setMode("local");
    setSeeds((current) => new Set([...(mode === "local" ? current : []), id]));
  }

  function focusNode(node: KnowledgeNode) {
    selectNode(node.id);
    if (mode === "local") setSeeds((current) => new Set([...current, node.id]));
  }

  function clearFilters() {
    setQuery("");
    setProject("");
    setDepartment("");
    setDate("");
    setCategories(new Set(categoryKeys));
  }

  function changeView(next: boolean) {
    clearFilters();
    setView(next);
    setSelectedId("");
    setMode("global");
    setSeeds(new Set());
    setSource(null);
  }

  async function extract() {
    setExtracting(true);
    try {
      const records = await extractRelationships(scope);
      toast.success(`Extracted ${records.length} graph ${records.length === 1 ? "relationship" : "relationships"}`);
      await reload();
    } catch (problem) {
      toast.error(extractApiError(problem, "Could not extract relationships"));
    } finally {
      setExtracting(false);
    }
  }

  const hasFilters = Boolean(project || department || date || query || categories.size !== categoryKeys.length);
  const fallback = selected || matches[0];
  const noGraph = !visible.nodes.length;

  return (
    <div className="knowledge-page graph-page">
      <header className="knowledge-page-heading">
        <div><h2>Organizational Knowledge Graph</h2><p>Trace how people, projects, incidents, and solutions are connected.</p></div>
        <KnowledgeMode sample={sample} onChange={changeView} />
      </header>

      <div className="graph-view-toolbar">
        <div className="graph-view-switch" role="group" aria-label="Graph view">
          <button type="button" aria-pressed={mode === "global"} onClick={() => { setMode("global"); setSeeds(new Set()); }}><Globe size={16} /> Global graph</button>
          <button type="button" aria-pressed={mode === "local"} disabled={!fallback} onClick={() => fallback && expandNode(fallback.id)}><GitBranch size={16} /> Focused local graph</button>
        </div>
        <div className="graph-page-actions">
          {!sample && <><button type="button" className="echo-btn-secondary" onClick={() => void reload()} disabled={loading}><RefreshCw size={15} /> Refresh</button>
            <button type="button" className="echo-btn-primary" onClick={extract} disabled={extracting}><Sparkles size={15} /> {extracting ? "Extracting…" : "Extract relationships"}</button></>}
          {sample && <Link className="knowledge-text-link" to="/discovery?example=nova">Review sample discovery <ArrowUpRight size={14} /></Link>}
          {!inspectorOpen && <button type="button" className="echo-btn-secondary" onClick={() => setInspectorOpen(true)}><PanelRightOpen size={15} /> Show node details</button>}
        </div>
      </div>

      <section className="echo-card graph-toolbar" aria-label="Graph filters and entity search">
        <div className="graph-toolbar-top">
          <form role="search" className="graph-search" onSubmit={(event) => { event.preventDefault(); if (query.trim() && matches[0]) focusNode(matches[0]); }}>
            <Search size={16} /><input type="search" value={query} onChange={(event) => setQuery(event.target.value)}
              aria-label="Search graph entities" placeholder="Search people, documents, or topics…" />
            {!!query && <span>{matches.length} {matches.length === 1 ? "match" : "matches"}</span>}
          </form>
          <label className="graph-entity-picker"><CircleDot size={15} /><select aria-label="Select graph entity"
            value={selected && matches.some(({ id }) => id === selected.id) ? selected.id : ""}
            onChange={(event) => { const node = byId.get(event.target.value); if (node) focusNode(node); }}>
            <option value="">Select an entity</option>
            {matches.map((node) => <option value={node.id} key={node.id}>{node.title}</option>)}
          </select></label>
        </div>
        <button type="button" className="graph-mobile-filter-toggle echo-btn-secondary"
          aria-expanded={filtersOpen} aria-controls="graph-filter-controls" onClick={() => setFiltersOpen(!filtersOpen)}>
          <SlidersHorizontal size={15} /> Graph filters{hasFilters ? " · Active" : ""}
        </button>
        <div id="graph-filter-controls" className={`graph-filter-controls ${filtersOpen ? "is-open" : ""}`}>
          <div className="knowledge-filter-bar graph-filter-bar">
            <span><SlidersHorizontal size={15} /> Filters</span>
            <label><span className="sr-only">Graph project</span><select value={project} onChange={(event) => setProject(event.target.value)}>
              <option value="">All projects</option>{projectChoices.map((item) => <option key={item}>{item}</option>)}</select></label>
            <label><span className="sr-only">Graph department</span><select value={department} onChange={(event) => setDepartment(event.target.value)}>
              <option value="">All departments</option>{departmentChoices.map((item) => <option key={item}>{item}</option>)}
              <option value="unrecorded">Department not recorded</option></select></label>
            <label><span className="sr-only">Graph source date</span><select value={date} onChange={(event) => setDate(event.target.value)}>
              <option value="">All dates</option><option value="30">Last 30 days</option><option value="90">Last 90 days</option><option value="365">Last year</option></select></label>
            <button type="button" className="graph-label-toggle" aria-pressed={showLabels} onClick={() => setShowLabels(!showLabels)}><Eye size={14} /> All relationship labels</button>
            {hasFilters && <button type="button" className="knowledge-clear" onClick={clearFilters}>Clear filters</button>}
          </div>
          <div className="graph-category-row" role="group" aria-label="Entity types">
            {categoryKeys.map((key: GraphCategory) => {
              const style = graphCategories[key];
              return <button type="button" aria-pressed={categories.has(key)} key={key} onClick={() => setCategories((current) => {
                const next = new Set(current); if (next.has(key)) next.delete(key); else next.add(key); return next;
              })}><i style={{ background: style.fill, borderColor: style.outline }} />{style.label}</button>;
            })}
            <span><i /> Cross-project relationship</span>
          </div>
        </div>
      </section>

      {!sample && partial && !loading && <p className="knowledge-muted graph-data-note">Some source metadata is unavailable. Relationships with supporting records are shown.</p>}
      <div className={`graph-workspace ${inspectorOpen ? "has-inspector" : ""}`}>
        <div className="graph-canvas-slot">
          {!sample && loading ? <div className="echo-card graph-canvas-placeholder"><KnowledgeSkeleton label="Loading knowledge relationships…" /></div>
            : error && !sample && noGraph ? <div className="echo-card graph-canvas-placeholder"><KnowledgeState title="The graph is unavailable" onRetry={() => void reload()}>{error}</KnowledgeState></div>
            : noGraph ? <div className="echo-card graph-canvas-placeholder"><KnowledgeState title={hasFilters ? "No entities match these filters" : "No relationships to display"}>
              {hasFilters ? "Clear the filters or return to the global graph." : "Extract relationships from existing organizational memory or open the sample graph."}
            </KnowledgeState></div>
            : <GraphCanvas key={sample ? "sample" : "live"} network={visible} selected={selected?.id || ""}
              highlighted={highlighted} showLabels={showLabels} onSelect={selectNode} onExpand={expandNode} />}
          {!sample && error && !noGraph && <p className="knowledge-error" role="alert">{error}</p>}
        </div>
        {inspectorOpen && <NodeDetailsPanel node={selected} edges={network.edges} byId={byId} sample={sample}
          onClose={() => setInspectorOpen(false)} onExpand={expandNode} onSelect={(id) => {
            const node = byId.get(id);
            if (!node) return;
            if (!eligible.nodes.some((item) => item.id === id)) clearFilters();
            focusNode(node);
          }} onEvidence={setSource} />}
      </div>
      <EvidenceDialog open={!!source} title={source?.title || "Source evidence"} description={sample ? "Illustrative source" : "Source reference"} onClose={() => setSource(null)}>
        {source && <div className="knowledge-dialog-body"><EvidenceList sources={[source]} example={sample} /></div>}
      </EvidenceDialog>
    </div>
  );
}

export default function KnowledgeGraph() {
  const { organizationId, projectId, principalId } = useScope();
  const scope = useMemo(() => ({ organizationId, projectId, principalId }), [organizationId, projectId, principalId]);
  const [params] = useSearchParams();
  const example = params.get("example") === "nova";
  const entity = params.get("entity") || "";
  return <GraphWorkspace key={JSON.stringify([organizationId, projectId, principalId, example, entity])} scope={scope} example={example} entity={entity} />;
}
