import { useEffect, useMemo, useRef, useState } from "react";
import ForceGraph3D from "3d-force-graph";
import * as THREE from "three";
import SpriteText from "three-spritetext";
import {
  Box,
  LocateFixed,
  Maximize2,
  Orbit,
  Pause,
  RefreshCw,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { graphCategories } from "../../features/knowledge/graph";

export default function GraphCanvas({
  network,
  nodes: nodesProp,
  edges: edgesProp,
  selected,
  selectedNodeId: selectedNodeIdProp,
  highlighted,
  highlightedNodeIds: highlightedNodeIdsProp,
  showLabels,
  showEdgeLabels: showEdgeLabelsProp,
  onSelect,
  onSelectNode,
  onExpand,
  onExpandNode,
}) {
  const nodes = useMemo(() => network?.nodes ?? nodesProp ?? [], [network, nodesProp]);
  const edges = useMemo(() => network?.edges ?? edgesProp ?? [], [network, edgesProp]);
  const selectedNodeId = selected ?? selectedNodeIdProp ?? "";
  const highlightedNodeIds = highlighted ?? highlightedNodeIdsProp;
  const showEdgeLabels = showLabels ?? showEdgeLabelsProp ?? false;

  const wrapperRef = useRef(null);
  const canvasHostRef = useRef(null);
  const graphRef = useRef(null);

  const [hoveredNodeId, setHoveredNodeId] = useState(null);
  const [hoveredLinkId, setHoveredLinkId] = useState(null);
  const [selectedEdge, setSelectedEdge] = useState(null);
  const [autoOrbit, setAutoOrbit] = useState(false);
  const [minimapData, setMinimapData] = useState({ nodes: [], edges: [] });

  const selectCb = onSelect ?? onSelectNode;
  const expandCb = onExpand ?? onExpandNode;
  const callbacksRef = useRef({ selectCb, expandCb });
  callbacksRef.current = { selectCb, expandCb };

  const stateRef = useRef({
    selectedNodeId,
    hoveredNodeId,
    hoveredLinkId,
    highlightedNodeIds,
    showEdgeLabels,
  });
  stateRef.current = {
    selectedNodeId,
    hoveredNodeId,
    hoveredLinkId,
    highlightedNodeIds,
    showEdgeLabels,
  };

  const lastClickRef = useRef({ id: null, time: 0 });

  const neighborMap = useMemo(() => {
    const map = new Map();
    for (const n of nodes) map.set(n.id, new Set([n.id]));
    for (const e of edges) {
      const src = typeof e.source === "object" ? e.source.id : e.source;
      const tgt = typeof e.target === "object" ? e.target.id : e.target;
      if (!map.has(src)) map.set(src, new Set([src]));
      if (!map.has(tgt)) map.set(tgt, new Set([tgt]));
      map.get(src).add(tgt);
      map.get(tgt).add(src);
    }
    return map;
  }, [nodes, edges]);
  const neighborMapRef = useRef(neighborMap);
  neighborMapRef.current = neighborMap;

  const nodeTitleMap = useMemo(() => {
    return new Map(nodes.map((n) => [n.id, n.title || n.label || n.id]));
  }, [nodes]);

  const isNodeHighlighted = (nodeId) => {
    const { hoveredNodeId: hId, selectedNodeId: sId, highlightedNodeIds: searchIds } = stateRef.current;
    const focusId = hId || sId;
    if (focusId) {
      const set = neighborMapRef.current.get(focusId);
      return set ? set.has(nodeId) : nodeId === focusId;
    }
    if (searchIds && searchIds.size > 0) {
      return searchIds.has(nodeId);
    }
    return true;
  };

  const isLinkHighlighted = (link) => {
    const { hoveredNodeId: hId, selectedNodeId: sId, hoveredLinkId: hlId, highlightedNodeIds: searchIds } = stateRef.current;
    if (hlId && link.id === hlId) return true;
    const src = typeof link.source === "object" ? link.source.id : link.source;
    const tgt = typeof link.target === "object" ? link.target.id : link.target;
    const focusId = hId || sId;
    if (focusId) {
      return src === focusId || tgt === focusId;
    }
    if (searchIds && searchIds.size > 0) {
      return searchIds.has(src) && searchIds.has(tgt);
    }
    return true;
  };

  const syncMinimap = () => {
    const fg = graphRef.current;
    if (!fg) return;
    const gd = fg.graphData();
    const gNodes = gd.nodes || [];
    const gLinks = gd.links || [];
    const positioned = gNodes.filter((n) => Number.isFinite(n.x) && Number.isFinite(n.y));
    if (positioned.length === 0) return;

    let minX = Infinity, maxX = -Infinity, minZ = Infinity, maxZ = -Infinity;
    for (const n of positioned) {
      const px = n.x;
      const pz = Number.isFinite(n.z) ? (n.y * 0.65 + n.z * 0.35) : n.y;
      if (px < minX) minX = px;
      if (px > maxX) maxX = px;
      if (pz < minZ) minZ = pz;
      if (pz > maxZ) maxZ = pz;
    }
    const pad = 25;
    minX -= pad;
    maxX += pad;
    minZ -= pad;
    maxZ += pad;
    const spanW = Math.max(maxX - minX, 60);
    const spanH = Math.max(maxZ - minZ, 60);

    const miniW = 168;
    const miniH = 108;
    const scale = Math.min(miniW / spanW, miniH / spanH);
    const offX = (miniW - spanW * scale) / 2;
    const offY = (miniH - spanH * scale) / 2;

    const mNodes = positioned.map((n) => {
      const pz = Number.isFinite(n.z) ? (n.y * 0.65 + n.z * 0.35) : n.y;
      const cat = graphCategories[n.category] || graphCategories.topic;
      return {
        id: n.id,
        title: n.title || n.label || n.id,
        x: offX + (n.x - minX) * scale,
        y: offY + (pz - minZ) * scale,
        color: cat.outline,
        selected: n.id === stateRef.current.selectedNodeId,
      };
    });
    const byId = new Map(mNodes.map((m) => [m.id, m]));
    const mEdges = gLinks
      .map((l) => {
        const sid = typeof l.source === "object" ? l.source.id : l.source;
        const tid = typeof l.target === "object" ? l.target.id : l.target;
        return { id: l.id, s: byId.get(sid), t: byId.get(tid), cross: Boolean(l.crossProject) };
      })
      .filter((e) => e.s && e.t);

    setMinimapData({ nodes: mNodes, edges: mEdges });
  };

  useEffect(() => {
    if (!canvasHostRef.current || !wrapperRef.current) return undefined;

    const fg = ForceGraph3D({ controlType: "orbit" })(canvasHostRef.current)
      .backgroundColor("#FAF9F6")
      .showNavInfo(false)
      .nodeId("id")
      .enableNodeDrag(true)
      .d3AlphaDecay(0.03)
      .d3VelocityDecay(0.28)
      .nodeThreeObjectExtend(false)
      .nodeThreeObject((node) => {
        const cat = graphCategories[node.category] || graphCategories.topic;
        const active = isNodeHighlighted(node.id);
        const isSelected = node.id === stateRef.current.selectedNodeId;
        const isHovered = node.id === stateRef.current.hoveredNodeId;
        const radius = node.category === "project" ? 9.5 : node.category === "incident" ? 8 : 7;

        const group = new THREE.Group();

        const sphereGeom = new THREE.SphereGeometry(radius, 28, 28);
        const baseColor = new THREE.Color(cat.fill);
        const sphereColor = active
          ? baseColor
          : baseColor.clone().lerp(new THREE.Color("#334155"), 0.28);
        const sphereMat = new THREE.MeshStandardMaterial({
          color: sphereColor,
          roughness: active ? 0.24 : 0.48,
          metalness: 0.08,
          emissive: new THREE.Color(isSelected ? "#FF7B6B" : isHovered ? "#D66B60" : cat.outline),
          emissiveIntensity: isSelected ? 0.58 : isHovered ? 0.4 : active ? 0.16 : 0.04,
          transparent: true,
          opacity: active ? 1.0 : 0.74,
        });
        const sphere = new THREE.Mesh(sphereGeom, sphereMat);
        group.add(sphere);

        if (node.category === "project" || isSelected || isHovered) {
          const ringGeom = new THREE.TorusGeometry(radius + 2.6, isSelected ? 0.95 : 0.55, 12, 42);
          const ringMat = new THREE.MeshBasicMaterial({
            color: new THREE.Color(isSelected ? "#FF6B5B" : isHovered ? "#D66B60" : cat.outline),
            transparent: true,
            opacity: active ? 0.98 : 0.45,
          });
          const ring = new THREE.Mesh(ringGeom, ringMat);
          ring.rotation.x = Math.PI / 2.4;
          group.add(ring);
        }

        const displayTitle = node.title || node.label || node.id;
        const label = new SpriteText(displayTitle);
        label.color = isSelected ? "#091524" : active ? "#1B3048" : "#2C3B4E";
        label.textHeight = isSelected ? 4.8 : active ? 3.8 : 3.5;
        label.fontFace = "Inter, system-ui, sans-serif";
        label.fontWeight = isSelected ? "800" : active ? "700" : "600";
        label.backgroundColor = isSelected
          ? "#FFFFFF"
          : active
            ? "rgba(255, 255, 255, 0.96)"
            : "rgba(236, 234, 228, 0.92)";
        label.borderColor = isSelected
          ? "#D66B60"
          : active
            ? cat.outline
            : "rgba(100, 116, 139, 0.45)";
        label.borderWidth = isSelected ? 1.2 : active ? 0.6 : 0.4;
        label.borderRadius = 3.5;
        label.padding = [1.6, 3.2];
        label.position.set(0, -(radius + 6.5), 0);
        group.add(label);

        return group;
      })
      .linkColor((link) => {
        if (!isLinkHighlighted(link)) return "rgba(90, 108, 128, 0.48)";
        return link.crossProject ? "#E05A4E" : "#4A647D";
      })
      .linkOpacity(0.9)
      .linkWidth((link) => {
        if (!isLinkHighlighted(link)) return 0.8;
        return link.crossProject ? 2.4 : 1.3;
      })
      .linkDirectionalArrowLength(4.2)
      .linkDirectionalArrowRelPos(0.92)
      .linkDirectionalArrowColor((link) => (link.crossProject ? "#D66B60" : "#557EA1"))
      .linkDirectionalParticles((link) => (link.crossProject && isLinkHighlighted(link) ? 3 : 0))
      .linkDirectionalParticleWidth(2.6)
      .linkDirectionalParticleSpeed(0.006)
      .linkDirectionalParticleColor(() => "#D66B60")
      .linkThreeObjectExtend(true)
      .linkThreeObject((link) => {
        const show =
          stateRef.current.showEdgeLabels ||
          (stateRef.current.hoveredNodeId && isLinkHighlighted(link)) ||
          stateRef.current.hoveredLinkId === link.id;
        if (!show) return new THREE.Object3D();
        const sprite = new SpriteText(link.label || "");
        sprite.color = link.crossProject ? "#9B4138" : "#4A5967";
        sprite.textHeight = 2.6;
        sprite.fontFace = "Inter, system-ui, sans-serif";
        sprite.fontWeight = "600";
        sprite.backgroundColor = "rgba(250, 249, 246, 0.92)";
        sprite.borderColor = link.crossProject ? "rgba(214, 107, 96, 0.55)" : "rgba(224, 226, 229, 0.9)";
        sprite.borderWidth = 0.3;
        sprite.borderRadius = 2.5;
        sprite.padding = [1, 2.4];
        return sprite;
      })
      .linkPositionUpdate((sprite, { start, end }) => {
        if (!sprite || !start || !end) return;
        sprite.position.set(
          start.x + (end.x - start.x) * 0.5,
          start.y + (end.y - start.y) * 0.5,
          start.z + (end.z - start.z) * 0.5
        );
      })
      .onNodeClick((node) => {
        if (!node) return;
        setSelectedEdge(null);
        const now = Date.now();
        const isDouble = lastClickRef.current.id === node.id && now - lastClickRef.current.time < 340;
        lastClickRef.current = { id: node.id, time: now };

        if (isDouble) {
          callbacksRef.current.expandCb?.(node.id);
        } else {
          callbacksRef.current.selectCb?.(node.id);
        }

        const dist = 115;
        const mag = Math.hypot(node.x || 1, node.y || 1, node.z || 1) || 1;
        const ratio = 1 + dist / mag;
        fg.cameraPosition(
          { x: (node.x || 0) * ratio, y: (node.y || 0) * ratio + 18, z: (node.z || 10) * ratio },
          node,
          650
        );
      })
      .onNodeHover((node) => {
        if (canvasHostRef.current) {
          canvasHostRef.current.style.cursor = node ? "pointer" : "grab";
        }
        setHoveredNodeId(node ? node.id : null);
      })
      .onNodeDragEnd((node) => {
        node.fx = node.x;
        node.fy = node.y;
        node.fz = node.z;
        syncMinimap();
      })
      .onLinkClick((link) => {
        if (!link) return;
        const evList = Array.isArray(link.evidence) ? link.evidence : [];
        const firstEv = evList[0];
        const evText =
          typeof link.evidence === "string"
            ? link.evidence
            : firstEv?.excerpt || firstEv?.title || "";
        const sourceDoc = link.sourceDoc || firstEv?.title || firstEv?.documentId || "Knowledge Graph";
        setSelectedEdge({
          id: link.id,
          source: typeof link.source === "object" ? link.source.id : link.source,
          target: typeof link.target === "object" ? link.target.id : link.target,
          label: link.label,
          crossProject: Boolean(link.crossProject),
          evidenceText: evText,
          sourceDoc,
        });
      })
      .onLinkHover((link) => {
        if (canvasHostRef.current) {
          canvasHostRef.current.style.cursor = link ? "pointer" : "grab";
        }
        setHoveredLinkId(link ? link.id : null);
      })
      .onBackgroundClick(() => {
        setSelectedEdge(null);
      })
      .onEngineStop(() => {
        syncMinimap();
      });

    const scene = fg.scene();
    scene.add(new THREE.AmbientLight(0xffffff, 0.92));
    const dirLight = new THREE.DirectionalLight(0xfffaf0, 1.0);
    dirLight.position.set(120, 180, 140);
    scene.add(dirLight);

    const linkForce = fg.d3Force("link");
    if (linkForce) linkForce.distance(65);
    const chargeForce = fg.d3Force("charge");
    if (chargeForce) chargeForce.strength(-220);

    const controls = fg.controls();
    if (controls) {
      controls.enableDamping = true;
      controls.dampingFactor = 0.08;
      controls.autoRotateSpeed = 0.7;
    }

    graphRef.current = fg;

    const resize = () => {
      if (!wrapperRef.current || !graphRef.current) return;
      const rect = wrapperRef.current.getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0) {
        graphRef.current.width(rect.width).height(Math.max(rect.height, 420));
      }
    };
    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(wrapperRef.current);

    return () => {
      ro.disconnect();
      fg._destructor?.();
      graphRef.current = null;
    };
  }, []);

  useEffect(() => {
    const fg = graphRef.current;
    if (!fg) return;
    const clonedNodes = nodes.map((n) => ({ ...n }));
    const clonedLinks = edges.map((e) => ({
      ...e,
      source: typeof e.source === "object" ? e.source.id : e.source,
      target: typeof e.target === "object" ? e.target.id : e.target,
    }));
    fg.graphData({ nodes: clonedNodes, links: clonedLinks });
    window.setTimeout(() => {
      fg.zoomToFit(500, 60);
      syncMinimap();
    }, 350);
  }, [nodes, edges]);

  useEffect(() => {
    const fg = graphRef.current;
    if (!fg) return;
    fg.nodeThreeObject(fg.nodeThreeObject());
    fg.linkColor(fg.linkColor());
    fg.linkWidth(fg.linkWidth());
    fg.linkDirectionalParticles(fg.linkDirectionalParticles());
    fg.linkThreeObject(fg.linkThreeObject());
    syncMinimap();
  }, [selectedNodeId, hoveredNodeId, hoveredLinkId, highlightedNodeIds, showEdgeLabels]);

  useEffect(() => {
    const controls = graphRef.current?.controls?.();
    if (controls) {
      controls.autoRotate = autoOrbit;
    }
  }, [autoOrbit]);

  const handleZoom = (factor) => {
    const fg = graphRef.current;
    if (!fg) return;
    const cam = fg.camera();
    const pos = cam.position;
    fg.cameraPosition(
      { x: pos.x * factor, y: pos.y * factor, z: pos.z * factor },
      undefined,
      300
    );
  };

  const handleFit = () => {
    graphRef.current?.zoomToFit(450, 60);
  };

  const handleRelayout = () => {
    const fg = graphRef.current;
    if (!fg) return;
    const gd = fg.graphData();
    for (const n of gd.nodes || []) {
      delete n.fx;
      delete n.fy;
      delete n.fz;
    }
    fg.d3ReheatSimulation();
    window.setTimeout(() => fg.zoomToFit(450, 60), 400);
  };

  const focusNodeFromMinimap = (nodeId) => {
    const fg = graphRef.current;
    if (!fg) return;
    const target = (fg.graphData().nodes || []).find((n) => n.id === nodeId);
    callbacksRef.current.selectCb?.(nodeId);
    if (target) {
      const dist = 115;
      const mag = Math.hypot(target.x || 1, target.y || 1, target.z || 1) || 1;
      const ratio = 1 + dist / mag;
      fg.cameraPosition(
        { x: (target.x || 0) * ratio, y: (target.y || 0) * ratio + 18, z: (target.z || 10) * ratio },
        target,
        550
      );
    }
  };

  return (
    <div
      ref={wrapperRef}
      className="relative h-full min-h-[520px] w-full overflow-hidden rounded-xl border border-[#E0E2E5] bg-[#FAF9F6]"
    >
      <div className="pointer-events-none absolute inset-x-3.5 top-3.5 z-10 flex flex-wrap items-start justify-between gap-2">
        <div className="pointer-events-auto flex flex-wrap items-center gap-2 rounded-lg border border-[#E0E2E5] bg-[#FAF9F6]/90 px-3 py-1.5 text-[11px] text-[#4A5664] shadow-sm backdrop-blur-sm">
          <span className="inline-flex items-center gap-1 font-bold text-[#1B3048]">
            <Box className="h-3.5 w-3.5 text-[#557EA1]" />
            3D WebGL
          </span>
          <span>•</span>
          <span className="font-semibold text-[#1B3048]">{nodes.length} nodes</span>
          <span>•</span>
          <span>{edges.length} links</span>
          <span className="hidden md:inline">•</span>
          <span className="hidden items-center gap-1.5 md:inline-flex">
            <span className="inline-block h-0.5 w-4 border-t-2 border-dashed border-[#D66B60]" />
            Animated cross-project flow
          </span>
          <span className="hidden 2xl:inline text-[#5E6772]">
            • Orbit / right-drag pan • Drag node to pin • Click link for evidence
          </span>
        </div>

        <div className="pointer-events-auto flex items-center gap-1 rounded-lg border border-[#E0E2E5] bg-white/95 p-1 shadow-sm">
          <button
            type="button"
            onClick={() => setAutoOrbit((v) => !v)}
            className={`inline-flex items-center gap-1 rounded-md px-2 py-1.5 text-[11px] font-semibold transition ${
              autoOrbit
                ? "bg-[#1B3048] text-white"
                : "text-[#1B3048] hover:bg-[#E4EDF5]"
            }`}
            title="Toggle 3D auto-orbit"
            aria-label="Toggle 3D auto-orbit"
          >
            {autoOrbit ? <Pause className="h-3.5 w-3.5" /> : <Orbit className="h-3.5 w-3.5" />}
            <span className="hidden sm:inline">Orbit</span>
          </button>
          <button
            type="button"
            onClick={() => handleZoom(0.75)}
            className="rounded-md p-1.5 text-[#1B3048] transition hover:bg-[#E4EDF5]"
            title="Zoom in"
            aria-label="Zoom in"
          >
            <ZoomIn className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={() => handleZoom(1.3)}
            className="rounded-md p-1.5 text-[#1B3048] transition hover:bg-[#E4EDF5]"
            title="Zoom out"
            aria-label="Zoom out"
          >
            <ZoomOut className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={handleFit}
            className="rounded-md p-1.5 text-[#1B3048] transition hover:bg-[#E4EDF5]"
            title="Fit 3D graph to screen"
            aria-label="Fit graph"
          >
            <Maximize2 className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={handleRelayout}
            className="rounded-md p-1.5 text-[#1B3048] transition hover:bg-[#E4EDF5]"
            title="Release pinned nodes & re-run 3D layout"
            aria-label="Re-layout graph"
          >
            <RefreshCw className="h-4 w-4" />
          </button>
        </div>
      </div>

      {selectedEdge && (
        <div className="absolute bottom-3.5 left-3.5 z-10 max-w-md rounded-xl border border-[#E0E2E5] bg-white/95 p-3 text-xs shadow-md backdrop-blur-sm">
          <div className="flex items-start justify-between gap-2">
            <div>
              <span
                className={`inline-block rounded-full px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ${
                  selectedEdge.crossProject
                    ? "bg-[#F9E1DE] text-[#9B4138]"
                    : "bg-[#DCEAF7] text-[#1B3048]"
                }`}
              >
                {selectedEdge.crossProject ? "Cross-Project Bridge" : "Relationship"}
              </span>
              <p className="mt-1 font-semibold text-[#1B3048]">
                <button
                  type="button"
                  onClick={() => focusNodeFromMinimap(selectedEdge.source)}
                  className="underline decoration-[#557EA1] hover:text-[#D66B60]"
                >
                  {nodeTitleMap.get(selectedEdge.source) || selectedEdge.source}
                </button>{" "}
                <span className="text-[#557EA1]">—[{selectedEdge.label}]→</span>{" "}
                <button
                  type="button"
                  onClick={() => focusNodeFromMinimap(selectedEdge.target)}
                  className="underline decoration-[#557EA1] hover:text-[#D66B60]"
                >
                  {nodeTitleMap.get(selectedEdge.target) || selectedEdge.target}
                </button>
              </p>
            </div>
            <button
              type="button"
              onClick={() => setSelectedEdge(null)}
              className="rounded p-0.5 text-[#5E6772] hover:bg-[#F5F3EF] hover:text-[#1B3048]"
              aria-label="Close relationship details"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
          {selectedEdge.evidenceText && (
            <p className="mt-1.5 text-[11px] leading-relaxed text-[#4A5664]">
              {selectedEdge.evidenceText}
            </p>
          )}
          <p className="mt-1 text-[10px] font-medium text-[#5E6772]">
            Source: {selectedEdge.sourceDoc}
          </p>
        </div>
      )}

      <div ref={canvasHostRef} className="h-full w-full" />

      <div className="absolute bottom-3.5 right-3.5 z-10 overflow-hidden rounded-lg border border-[#E0E2E5] bg-[#FAF9F6]/95 p-1.5 shadow-sm backdrop-blur-sm">
        <div className="mb-1 flex items-center justify-between px-1 text-[10px] font-semibold uppercase tracking-wider text-[#5E6772]">
          <span>3D Minimap</span>
          <button
            type="button"
            onClick={handleFit}
            className="text-[#1B3048] hover:text-[#D66B60]"
            title="Reset 3D camera"
          >
            <LocateFixed className="h-3 w-3" />
          </button>
        </div>
        <svg width="168" height="108" className="block rounded bg-[#F5F3EF]">
          {minimapData.edges.map((e) => (
            <line
              key={e.id}
              x1={e.s.x}
              y1={e.s.y}
              x2={e.t.x}
              y2={e.t.y}
              stroke={e.cross ? "#D66B60" : "#CBD5E1"}
              strokeWidth={e.cross ? 1.1 : 0.75}
              strokeDasharray={e.cross ? "2 2" : undefined}
            />
          ))}
          {minimapData.nodes.map((n) => (
            <circle
              key={n.id}
              cx={n.x}
              cy={n.y}
              r={n.selected ? 4.5 : 3}
              fill={n.selected ? "#D66B60" : n.color}
              className="cursor-pointer"
              role="button"
              tabIndex={0}
              aria-label={`Focus ${n.title}`}
              onClick={() => focusNodeFromMinimap(n.id)}
              onKeyDown={(evt) => {
                if (evt.key === "Enter" || evt.key === " ") {
                  evt.preventDefault();
                  focusNodeFromMinimap(n.id);
                }
              }}
            />
          ))}
        </svg>
      </div>
    </div>
  );
}
