import { useCallback, useEffect, useMemo, useState } from "react";
import {
  GitBranch,
  Maximize2,
  RefreshCw,
  Search,
  Sparkles,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { toast } from "sonner";
import {
  extractApiError,
  extractRelationships,
  listRelationships,
} from "../api/graph";
import { useScope } from "../context/ScopeContext";
import { EmptyState, ErrorState, LoadingState } from "../components/common/StateViews";

const TYPE_COLORS = {
  person: "#EC4899",
  project: "#3B82F6",
  organization: "#8B5CF6",
  decision: "#6366F1",
  document: "#10B981",
  issue: "#F43F5E",
  solution: "#14B8A6",
  technology: "#F59E0B",
  memory: "#64748B",
};

export default function KnowledgeGraph() {
  const { organizationId, projectId } = useScope();
  const [relationships, setRelationships] = useState([]);
  const [loading, setLoading] = useState(true);
  const [extracting, setExtracting] = useState(false);
  const [error, setError] = useState(null);
  const [searchTerm, setSearchTerm] = useState("");
  const [selectedNodeId, setSelectedNodeId] = useState(null);

  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const rels = await listRelationships({ organizationId });
      setRelationships(rels);
    } catch (err) {
      setError(extractApiError(err, "Failed to load Neo4j knowledge graph"));
    } finally {
      setLoading(false);
    }
  }, [organizationId]);

  useEffect(() => {
    load();
  }, [load]);

  const handleExtract = async () => {
    setExtracting(true);
    try {
      const created = await extractRelationships({ organizationId, projectId });
      toast.success(`Extracted ${created.length} graph relationship(s)`);
      await load();
    } catch (err) {
      toast.error(extractApiError(err, "Relationship extraction failed"));
    } finally {
      setExtracting(false);
    }
  };

  const { nodes, edges } = useMemo(() => {
    const filteredRels = searchTerm.trim()
      ? relationships.filter((r) => {
          const q = searchTerm.toLowerCase();
          return (
            r.source_id.toLowerCase().includes(q) ||
            r.target_id.toLowerCase().includes(q) ||
            r.relationship_type.toLowerCase().includes(q) ||
            r.evidence.toLowerCase().includes(q)
          );
        })
      : relationships;

    const nodeMap = new Map();
    for (const rel of filteredRels) {
      if (!nodeMap.has(rel.source_id)) {
        nodeMap.set(rel.source_id, { id: rel.source_id, type: rel.source_type });
      }
      if (!nodeMap.has(rel.target_id)) {
        nodeMap.set(rel.target_id, { id: rel.target_id, type: rel.target_type });
      }
    }

    const nodeList = Array.from(nodeMap.values());
    const cx = 360;
    const cy = 240;
    const radius = Math.max(130, Math.min(200, nodeList.length * 22));

    const positioned = nodeList.map((node, index) => {
      const angle = (2 * Math.PI * index) / Math.max(nodeList.length, 1);
      return {
        ...node,
        x: cx + radius * Math.cos(angle),
        y: cy + radius * Math.sin(angle),
      };
    });

    const posById = new Map(positioned.map((n) => [n.id, n]));
    const positionedEdges = filteredRels
      .map((rel) => ({
        ...rel,
        source: posById.get(rel.source_id),
        target: posById.get(rel.target_id),
      }))
      .filter((e) => e.source && e.target);

    return { nodes: positioned, edges: positionedEdges };
  }, [relationships, searchTerm]);

  const selectedNode = nodes.find((n) => n.id === selectedNodeId) || null;
  const connectedEdges = selectedNode
    ? edges.filter(
        (e) => e.source_id === selectedNode.id || e.target_id === selectedNode.id
      )
    : [];

  return (
    <div className="space-y-6">
      <div className="echo-card flex flex-wrap items-center justify-between gap-3 p-4">
        <div className="relative min-w-[240px] flex-1 max-w-md">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
          <input
            type="search"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder="Search entities, relationship types, evidence..."
            className="echo-input pl-9 py-1.5 text-xs"
          />
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleExtract}
            disabled={extracting}
            className="echo-btn-primary py-1.5 text-xs"
          >
            <Sparkles className="h-3.5 w-3.5" />
            {extracting ? "Extracting..." : "Extract Relationships"}
          </button>
          <button type="button" onClick={load} className="echo-btn-secondary py-1.5 text-xs">
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>
      </div>

      {loading ? (
        <LoadingState label="Querying knowledge graph..." />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : nodes.length === 0 ? (
        <EmptyState
          icon={GitBranch}
          title="No graph relationships available"
          description="Extract memories first and click Extract Relationships to populate Neo4j entity links."
          action={
            <button type="button" onClick={handleExtract} className="echo-btn-primary text-xs">
              Extract Relationships
            </button>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Interactive SVG Canvas */}
          <div className="echo-card relative overflow-hidden lg:col-span-8">
            <div className="flex items-center justify-between border-b border-slate-800 px-4 py-2.5 text-xs">
              <span className="text-slate-400">
                {nodes.length} entities • {edges.length} relationships
              </span>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => setZoom((z) => Math.min(2.5, +(z + 0.2).toFixed(1)))}
                  className="rounded p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
                  title="Zoom in"
                >
                  <ZoomIn className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  onClick={() => setZoom((z) => Math.max(0.4, +(z - 0.2).toFixed(1)))}
                  className="rounded p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
                  title="Zoom out"
                >
                  <ZoomOut className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setZoom(1);
                    setPan({ x: 0, y: 0 });
                  }}
                  className="rounded p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
                  title="Reset view"
                >
                  <Maximize2 className="h-4 w-4" />
                </button>
              </div>
            </div>

            <svg
              viewBox="0 0 720 480"
              className="h-[460px] w-full cursor-grab bg-slate-950/60 active:cursor-grabbing"
              onMouseDown={(e) =>
                setDragging({ startX: e.clientX - pan.x, startY: e.clientY - pan.y })
              }
              onMouseMove={(e) => {
                if (!dragging) return;
                setPan({ x: e.clientX - dragging.startX, y: e.clientY - dragging.startY });
              }}
              onMouseUp={() => setDragging(null)}
              onMouseLeave={() => setDragging(null)}
            >
              <g transform={`translate(${pan.x}, ${pan.y}) scale(${zoom})`}>
                {edges.map((edge) => {
                  const mx = (edge.source.x + edge.target.x) / 2;
                  const my = (edge.source.y + edge.target.y) / 2;
                  return (
                    <g key={edge.relationship_id}>
                      <line
                        x1={edge.source.x}
                        y1={edge.source.y}
                        x2={edge.target.x}
                        y2={edge.target.y}
                        stroke="#334155"
                        strokeWidth="1.5"
                      />
                      <text
                        x={mx}
                        y={my - 4}
                        textAnchor="middle"
                        fill="#94A3B8"
                        fontSize="9"
                      >
                        {edge.relationship_type}
                      </text>
                    </g>
                  );
                })}

                {nodes.map((node) => {
                  const isSelected = node.id === selectedNodeId;
                  const color = TYPE_COLORS[node.type?.toLowerCase()] || "#6366F1";
                  return (
                    <g
                      key={node.id}
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedNodeId(node.id);
                      }}
                      className="cursor-pointer"
                    >
                      <circle
                        cx={node.x}
                        cy={node.y}
                        r={isSelected ? 22 : 17}
                        fill={color}
                        fillOpacity="0.22"
                        stroke={isSelected ? "#FFFFFF" : color}
                        strokeWidth={isSelected ? 2.5 : 1.75}
                      />
                      <text
                        x={node.x}
                        y={node.y + 30}
                        textAnchor="middle"
                        fill="#E2E8F0"
                        fontSize="10"
                        fontWeight="500"
                      >
                        {node.id.slice(0, 22)}
                      </text>
                    </g>
                  );
                })}
              </g>
            </svg>
          </div>

          {/* Entity & Relationship Inspector */}
          <div className="echo-card p-5 lg:col-span-4">
            <h2 className="text-sm font-semibold text-slate-100">
              Entity Inspector
            </h2>
            {!selectedNode ? (
              <p className="mt-3 text-xs text-slate-400">
                Click any node in the graph to inspect its type, connected
                relationships, and source document references.
              </p>
            ) : (
              <div className="mt-3 space-y-3 text-xs">
                <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-3">
                  <p className="font-semibold text-slate-100">{selectedNode.id}</p>
                  <p className="mt-0.5 capitalize text-indigo-300">
                    Type: {selectedNode.type}
                  </p>
                </div>

                <p className="font-semibold text-slate-300">
                  Relationships ({connectedEdges.length})
                </p>
                <div className="max-h-72 space-y-2 overflow-y-auto">
                  {connectedEdges.map((rel) => (
                    <div
                      key={rel.relationship_id}
                      className="rounded-lg border border-slate-800 bg-slate-900/40 p-2.5"
                    >
                      <p className="font-medium text-indigo-300">
                        {rel.source_id} —[{rel.relationship_type}]→ {rel.target_id}
                      </p>
                      <p className="mt-1 text-slate-300">{rel.evidence}</p>
                      <p className="mt-1 text-[10px] text-slate-500">
                        Source Doc: {rel.source_document_id} • Chunk: {rel.source_chunk_id}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
