import { useMemo, useState } from "react";
import { ArrowUpRight, Network } from "lucide-react";
import { Link } from "react-router-dom";

const COLORS = {
  project: "#1B3048",
  issue: "#D66B60",
  problem: "#D66B60",
  decision: "#91AEC9",
  technology: "#91AEC9",
  document: "#DCEAF7",
};
const SLOTS = [[50, 50], [17, 44], [76, 24], [83, 65], [45, 16], [37, 82], [68, 86], [14, 76]];

function createPreview(relationships) {
  const entities = new Map();
  relationships.forEach(({ source_id, source_type, target_id, target_type }) => {
    if (source_id && !entities.has(source_id)) entities.set(source_id, source_type);
    if (target_id && !entities.has(target_id)) entities.set(target_id, target_type);
  });
  const nodes = Array.from(entities).slice(0, SLOTS.length).map(([id, type], index) => ({
    id, type, x: SLOTS[index][0], y: SLOTS[index][1],
  }));
  const lookup = new Map(nodes.map((node) => [node.id, node]));
  const edges = new Map();
  relationships.forEach(({ source_id, target_id }) => {
    const source = lookup.get(source_id);
    const target = lookup.get(target_id);
    if (source && target) edges.set(JSON.stringify([source_id, target_id]), [source, target]);
  });
  return { nodes, edges };
}

export default function GraphPreview({ relationships, unavailable }) {
  const { nodes, edges } = useMemo(() => createPreview(relationships), [relationships]);
  const [selectedId, setSelectedId] = useState(null);
  const selected = nodes.find((node) => node.id === selectedId);

  return (
    <section className="echo-card overview-panel">
      <div className="overview-panel-header">
        <div><h2>Knowledge graph</h2><p>Connections across your organization</p></div>
        <Link to="/graph" className="echo-icon-button overview-graph-link" aria-label="Open knowledge graph"><ArrowUpRight size={18} /></Link>
      </div>
      {nodes.length ? (
        <>
          <div className="overview-network" aria-label="Interactive knowledge graph preview">
            <svg aria-hidden="true" width="100%" height="100%">
              {Array.from(edges, ([key, [source, target]]) => (
                <line key={key} x1={`${source.x}%`} y1={`${source.y}%`} x2={`${target.x}%`} y2={`${target.y}%`}
                  stroke={selectedId && (source.id === selectedId || target.id === selectedId) ? "#587a9b" : "#c6d2dc"} />
              ))}
            </svg>
            {nodes.map((node, index) => (
              <button key={node.id} type="button" className={`overview-network-node ${index === 0 ? "is-primary" : ""}`}
                aria-label={`${node.id}, ${node.type || "entity"}`} aria-pressed={selectedId === node.id}
                title={node.id} style={{ left: `${node.x}%`, top: `${node.y}%`, "--node-color": COLORS[node.type] || "#B9CADB" }}
                onClick={() => setSelectedId((current) => current === node.id ? null : node.id)}>
                <span className={node.x < 24 ? "is-right" : ""}>{node.id.replaceAll("_", " ")}</span>
              </button>
            ))}
          </div>
          <p className="overview-graph-caption" aria-live="polite">
            {selected ? `${selected.id} · ${selected.type || "entity"}` : "Select a node to inspect an entity."}
          </p>
        </>
      ) : (
        <div className="overview-empty overview-graph-empty"><Network size={22} />
          <p>{unavailable ? "Knowledge graph is unavailable." : "No connected entities yet."}</p>
        </div>
      )}
    </section>
  );
}
