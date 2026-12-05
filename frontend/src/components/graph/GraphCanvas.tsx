import cytoscape from "cytoscape";
import type { Core, EventObject, Position, StylesheetStyle } from "cytoscape";
import { LocateFixed, Maximize2, Minus, Plus, ScanLine } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent, MouseEvent } from "react";
import { graphCategories } from "../../features/knowledge/graph";
import type { KnowledgeNetwork } from "../../features/knowledge/graph";

type MiniPoint = Position & { id: string; tint: string };
type MiniMap = { nodes: MiniPoint[]; edges: { id: string; source: MiniPoint; target: MiniPoint; cross: boolean }[];
  view: { x: number; y: number; width: number; height: number }; toGraph: (point: Position) => Position };
const miniWidth = 156;
const miniHeight = 104;

const baseStyles: StylesheetStyle[] = [
  { selector: "node", style: {
    width: 27, height: 27, "background-color": "data(fill)", "border-color": "data(outline)", "border-width": 1.8,
    label: "data(label)", "font-family": "Inter, system-ui, sans-serif", "font-size": 11, "font-weight": 600,
    color: "#1B3048", "text-valign": "bottom", "text-margin-y": 7, "text-wrap": "wrap", "text-max-width": "112px",
    "text-background-color": "#F9F7F2", "text-background-opacity": 0.94, "text-background-padding": "2px",
    "text-background-shape": "roundrectangle", "min-zoomed-font-size": 6,
  } },
  { selector: 'node[category = "project"]', style: { width: 38, height: 38 } },
  { selector: 'node[category = "incident"]', style: { width: 32, height: 32 } },
  { selector: "node.is-selected", style: { "border-width": 3, "border-color": "#A44F45", "overlay-color": "#D66B60", "overlay-opacity": 0.13, "overlay-padding": 6 } },
  { selector: "node.is-match", style: { "underlay-color": "#557EA1", "underlay-opacity": 0.24, "underlay-padding": 5 } },
  { selector: "node.is-unlabeled", style: { label: "" } },
  { selector: "edge", style: {
    width: 1.3, "line-color": "#A4B3C1", "curve-style": "bezier", "target-arrow-shape": "triangle",
    "target-arrow-color": "#A4B3C1", "arrow-scale": 0.66,
    "font-size": 9, "font-family": "Inter, system-ui, sans-serif", color: "#4A5967", "text-rotation": "autorotate",
    "text-background-color": "#F9F7F2", "text-background-opacity": 0.96, "text-background-padding": "2px",
    "min-zoomed-font-size": 6,
  } },
  { selector: "edge[cross = 1]", style: { "line-color": "#D66B60", "target-arrow-color": "#D66B60", "line-style": "dashed", width: 2, label: "data(label)" } },
  { selector: "edge.is-near", style: { width: 2, label: "data(label)" } },
  { selector: "edge.is-noted", style: { label: "data(label)" } },
  { selector: "node.is-dimmed, edge.is-dimmed", style: { opacity: 0.19 } },
];

function getMinimap(cy: Core): MiniMap | null {
  if (!cy.nodes().length) return null;
  const bounds = cy.nodes().boundingBox({ includeLabels: false });
  const pad = 40;
  const left = bounds.x1 - pad;
  const top = bounds.y1 - pad;
  const width = bounds.w + 2 * pad;
  const height = bounds.h + 2 * pad;
  const scale = Math.min(miniWidth / width, miniHeight / height);
  const xOffset = (miniWidth - width * scale) / 2;
  const yOffset = (miniHeight - height * scale) / 2;
  const toMini = (p: Position) => ({ x: xOffset + (p.x - left) * scale, y: yOffset + (p.y - top) * scale });
  const nodes = cy.nodes().map((item) => ({ id: item.id(), tint: String(item.data("outline")), ...toMini(item.position()) }));
  const positions = new Map(nodes.map((item) => [item.id, item]));
  const edges = cy.edges().map((item) => {
    const source = positions.get(item.source().id());
    const target = positions.get(item.target().id());
    return source && target ? { id: item.id(), source, target, cross: Boolean(item.data("cross")) } : null;
  }).filter((item) => item !== null);
  const extent = cy.extent();
  const start = toMini({ x: extent.x1, y: extent.y1 });
  const end = toMini({ x: extent.x2, y: extent.y2 });
  const x = Math.max(0, Math.min(miniWidth, start.x));
  const y = Math.max(0, Math.min(miniHeight, start.y));
  return {
    nodes, edges,
    view: { x, y, width: Math.max(0, Math.min(miniWidth, end.x) - x), height: Math.max(0, Math.min(miniHeight, end.y) - y) },
    toGraph: (p) => ({ x: left + (p.x - xOffset) / scale, y: top + (p.y - yOffset) / scale }),
  };
}

function runLayout(cy: Core) {
  cy.layout({
    name: "cose", fit: false, animate: false, randomize: true, nodeDimensionsIncludeLabels: true,
    componentSpacing: 84, nodeRepulsion: () => 9500, idealEdgeLength: () => 132,
  }).run();
  fitInitialViewport(cy);
}

function fitInitialViewport(cy: Core) {
  cy.fit(cy.elements(), 52);
  if (cy.zoom() > 1.65) {
    cy.zoom({ level: 1.65, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } });
  }
}

export default function GraphCanvas({ network, selected, highlighted, showLabels, onSelect, onExpand }: {
  network: KnowledgeNetwork; selected: string; highlighted: Set<string>; showLabels: boolean;
  onSelect: (id: string) => void; onExpand: (id: string) => void;
}) {
  const container = useRef<HTMLDivElement>(null);
  const graph = useRef<Core | null>(null);
  const callbacks = useRef({ onSelect, onExpand });
  const storedPositions = useRef(new Map<string, Position>());
  const [overview, setOverview] = useState<MiniMap | null>(null);
  const [zoom, setZoom] = useState(1);
  const [hover, setHover] = useState("");
  callbacks.current = { onSelect, onExpand };

  useEffect(() => {
    if (!container.current) return;
    const cy = cytoscape({ container: container.current, elements: [], style: baseStyles, wheelSensitivity: 0.2,
      minZoom: 0.2, maxZoom: 3.1, selectionType: "single", boxSelectionEnabled: false });
    graph.current = cy;
    let frame = 0;
    const update = () => {
      if (frame) return;
      frame = window.requestAnimationFrame(() => {
        frame = 0;
        setZoom(cy.zoom());
        setOverview(getMinimap(cy));
      });
    };
    cy.on("position pan zoom layoutstop add remove resize", update);
    cy.on("tap", "node", (event: EventObject) => callbacks.current.onSelect(event.target.id()));
    cy.on("dbltap", "node", (event: EventObject) => callbacks.current.onExpand(event.target.id()));
    cy.on("mouseover", "node", (event: EventObject) => setHover(event.target.id()));
    cy.on("mouseout", "node", () => setHover(""));
    const observer = new ResizeObserver(() => { cy.resize(); update(); });
    observer.observe(container.current);
    return () => {
      observer.disconnect();
      window.cancelAnimationFrame(frame);
      cy.stop();
      cy.destroy();
      graph.current = null;
    };
  }, []);

  useEffect(() => {
    const cy = graph.current;
    if (!cy) return;
    cy.nodes().forEach((item) => { storedPositions.current.set(item.id(), { ...item.position() }); });
    const knownPositions = network.nodes.every(({ id }) => storedPositions.current.has(id));
    const next = [
      ...network.nodes.map((item) => {
        const category = graphCategories[item.category];
        return { data: { id: item.id, label: item.title, category: item.category, fill: category.fill, outline: category.outline },
          position: storedPositions.current.get(item.id) };
      }),
      ...network.edges.map((item) => ({ data: { id: `edge:${item.id}`, source: item.source, target: item.target, label: item.label, cross: Number(item.crossProject) } })),
    ];
    cy.batch(() => { cy.elements().remove(); cy.add(next); });
    if (knownPositions) fitInitialViewport(cy);
    else runLayout(cy);
  }, [network]);

  useEffect(() => {
    const cy = graph.current;
    if (!cy) return;
    const focus = cy.$id(hover || selected);
    cy.batch(() => {
      cy.elements().removeClass("is-selected is-dimmed is-match is-near is-noted is-unlabeled");
      cy.$id(selected).addClass("is-selected");
      if (network.nodes.length > 60) cy.nodes().addClass("is-unlabeled");
      if (focus.nonempty()) {
        focus.closedNeighborhood().removeClass("is-unlabeled");
        focus.connectedEdges().addClass("is-near");
      }
      if (hover && focus.nonempty()) cy.elements().not(focus.closedNeighborhood()).addClass("is-dimmed");
      if (highlighted.size) cy.nodes().forEach((item) => {
        if (highlighted.has(item.id())) item.addClass("is-match").removeClass("is-unlabeled");
        else if (!hover) item.addClass("is-dimmed");
      });
      if (showLabels) cy.edges().addClass("is-noted");
    });
  }, [highlighted, hover, network, selected, showLabels]);

  function changeZoom(factor: number) {
    const cy = graph.current;
    if (cy) cy.zoom({ level: cy.zoom() * factor, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } });
  }

  function fitGraph() {
    const cy = graph.current;
    if (!cy) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) cy.fit(cy.elements(), 52);
    else cy.stop().animate({ fit: { eles: cy.elements(), padding: 52 } }, { duration: 180 });
  }

  function onCanvasKey(event: KeyboardEvent<HTMLDivElement>) {
    const movements: Record<string, Position> = { ArrowLeft: { x: 35, y: 0 }, ArrowRight: { x: -35, y: 0 },
      ArrowUp: { x: 0, y: 35 }, ArrowDown: { x: 0, y: -35 } };
    if (movements[event.key]) graph.current?.panBy(movements[event.key]);
    else if (event.key === "+" || event.key === "=") changeZoom(1.25);
    else if (event.key === "-") changeZoom(0.8);
    else if (event.key === "0") fitGraph();
    else return;
    event.preventDefault();
  }

  function panFromMinimap(event: MouseEvent<HTMLButtonElement>) {
    if (!overview || !graph.current) return;
    if (event.detail === 0) { fitGraph(); return; }
    const box = event.currentTarget.getBoundingClientRect();
    const point = overview.toGraph({ x: (event.clientX - box.left) * miniWidth / box.width,
      y: (event.clientY - box.top) * miniHeight / box.height });
    const cy = graph.current;
    cy.pan({ x: cy.width() / 2 - point.x * cy.zoom(), y: cy.height() / 2 - point.y * cy.zoom() });
  }

  return (
    <div className="knowledge-graph-canvas">
      <div className="graph-canvas-count"><span>{network.nodes.length} entities</span><span>{network.edges.length} relationships</span></div>
      <div ref={container} className="graph-cytoscape" tabIndex={0} role="region" aria-label="Interactive knowledge network"
        aria-describedby="graph-keyboard-help" onKeyDown={onCanvasKey} />
      <div className="graph-canvas-controls" role="group" aria-label="Graph viewport">
        <button type="button" aria-label="Zoom in" title="Zoom in" onClick={() => changeZoom(1.25)}><Plus size={17} /></button>
        <output aria-label="Current zoom">{Math.round(zoom * 100)}%</output>
        <button type="button" aria-label="Zoom out" title="Zoom out" onClick={() => changeZoom(0.8)}><Minus size={17} /></button>
        <button type="button" aria-label="Fit graph" title="Fit graph" onClick={fitGraph}><Maximize2 size={15} /></button>
        <button type="button" aria-label="Re-layout graph" title="Re-layout graph" onClick={() => { if (graph.current) runLayout(graph.current); }}><ScanLine size={15} /></button>
      </div>
      {overview && (
        <div className="graph-minimap">
          <span><LocateFixed size={13} /> Overview</span>
          <button type="button" aria-label="Pan with minimap or fit graph with Enter" onClick={panFromMinimap}>
            <svg viewBox={`0 0 ${miniWidth} ${miniHeight}`} aria-hidden="true">
              {overview.edges.map((item) => <line key={item.id} x1={item.source.x} y1={item.source.y} x2={item.target.x} y2={item.target.y}
                stroke={item.cross ? "#D66B60" : "#BFCBD4"} strokeDasharray={item.cross ? "3 2" : undefined} />)}
              {overview.nodes.map((item) => <circle key={item.id} cx={item.x} cy={item.y} r={item.id === selected ? 3.7 : 2.4} fill={item.tint} />)}
              <rect {...overview.view} rx={2} fill="#557EA1" fillOpacity={0.08} stroke="#557EA1" />
            </svg>
          </button>
        </div>
      )}
      <span className="sr-only" id="graph-keyboard-help">Use arrow keys to pan, plus and minus to zoom, and zero to fit the graph. Use the entity selector above to inspect nodes with the keyboard.</span>
    </div>
  );
}
