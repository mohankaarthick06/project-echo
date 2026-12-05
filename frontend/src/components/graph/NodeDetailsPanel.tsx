import { ArrowUpRight, CalendarDays, ChevronRight, CircleDot, Folder, PanelRightClose, Sparkles } from "lucide-react";
import { Link } from "react-router-dom";
import { EvidenceList } from "../discovery/DiscoveryComparison";
import { KnowledgeState } from "../ui/KnowledgeStates";
import { graphCategories } from "../../features/knowledge/graph";
import type { KnowledgeEdge, KnowledgeNode } from "../../features/knowledge/graph";
import type { EvidenceSource } from "../../features/knowledge/types";
import { displayDate } from "../../features/knowledge/format";

export default function NodeDetailsPanel({ node, edges, byId, sample, onClose, onSelect, onExpand, onEvidence }: {
  node?: KnowledgeNode; edges: KnowledgeEdge[]; byId: Map<string, KnowledgeNode>; sample: boolean;
  onClose: () => void; onSelect: (id: string) => void; onExpand: (id: string) => void; onEvidence: (source: EvidenceSource) => void;
}) {
  const neighbors = node ? edges.flatMap((edge) => {
    if (edge.source !== node.id && edge.target !== node.id) return [];
    const neighbor = byId.get(edge.source === node.id ? edge.target : edge.source);
    return neighbor ? [{ edge, neighbor }] : [];
  }) : [];
  const sections = [
    { title: "Connected documents", rows: neighbors.filter(({ neighbor }) => neighbor.category === "document") },
    { title: "Historical incidents", rows: neighbors.filter(({ neighbor }) => neighbor.category === "incident") },
    { title: "Related solutions", rows: neighbors.filter(({ neighbor }) => neighbor.category === "solution") },
    { title: "Other relationships", rows: neighbors.filter(({ neighbor }) => !["document", "incident", "solution"].includes(neighbor.category)) },
  ];
  const category = node ? graphCategories[node.category] : null;
  const ask = node && "/chat?" + new URLSearchParams({
    ...(sample ? { example: "payment" } : {}),
    q: `What do the available source records say about "${node.title}" and its related incidents or solutions?`,
  });
  return (
    <aside className="echo-card graph-inspector" aria-label="Node details">
      <header><h2><CircleDot size={16} /> Node details</h2>
        <button type="button" className="echo-icon-button" onClick={onClose} aria-label="Collapse node details"><PanelRightClose size={17} /></button>
      </header>
      {node && category ? (
        <div className="graph-inspector-body">
          <span className="graph-node-badge" style={{ background: category.tint }}><i style={{ background: category.fill, borderColor: category.outline }} />{category.singular}</span>
          <h3>{node.title}</h3>
          <p>{node.description || "No separate description is recorded. The relationships and cited evidence are listed below."}</p>
          <div className="graph-node-context">
            <div><Folder size={15} /><span><small>Associated project</small><strong>{node.projects.join(", ") || "Unrecorded"}</strong>{node.department && <small>{node.department}</small>}</span></div>
            <div><CalendarDays size={15} /><span><small>{node.date ? node.dateLabel || "Record date" : "Last updated"}</small>
              <strong>{displayDate(node.date) || "Unrecorded"}</strong></span></div>
          </div>
          <div className="graph-inspector-actions">
            {ask && <Link to={ask} className="echo-btn-primary"><Sparkles size={15} /> Ask AI about this entity</Link>}
            <button type="button" className="echo-btn-secondary" onClick={() => onExpand(node.id)}>Expand neighbors</button>
          </div>
          {sections.filter(({ rows }) => rows.length).map(({ title, rows }) => (
            <section className="graph-node-neighbors" key={title}>
              <h4>{title}</h4>
              <ul>{rows.map(({ edge, neighbor }) => (
                <li key={edge.id}>
                  <button type="button" onClick={() => onSelect(neighbor.id)}>
                    <i style={{ background: graphCategories[neighbor.category].fill, borderColor: graphCategories[neighbor.category].outline }} />
                    <span><strong>{neighbor.title}</strong><small>{edge.label}{edge.crossProject ? " · Cross-project" : ""}</small></span>
                    <ChevronRight size={14} />
                  </button>
                </li>
              ))}</ul>
            </section>
          ))}
          <section className="graph-node-evidence"><h4>Source citations <ArrowUpRight size={12} /></h4>
            <EvidenceList sources={node.evidence} example={sample} onSelect={onEvidence} /></section>
        </div>
      ) : <KnowledgeState title="Select an entity">Choose a node on the canvas or use the entity selector to inspect its evidence.</KnowledgeState>}
    </aside>
  );
}
