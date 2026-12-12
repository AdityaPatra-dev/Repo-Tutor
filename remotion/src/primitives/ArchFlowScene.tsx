import React, { useEffect, useMemo, useState } from "react";
import {
  continueRender,
  delayRender,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { getLength, getPointAtLength } from "@remotion/paths";
import ELK, { ElkNode, ElkExtendedEdge } from "elkjs/lib/elk.bundled.js";
import { StageShell, ProvenanceTag } from "../design/StageShell";
import { AssetIcon, AssetKind } from "../design/AssetIcon";
import {
  COLORS,
  FONT_FAMILY,
  RADII,
  SHADOWS,
  SPRING_PRESETS,
  TYPE_SCALE,
} from "../design/tokens";

export interface ArchNodeSpec {
  id: string;
  label: string;
  subtitle?: string;
  kind?: AssetKind;
  accent?: string;
}

export interface ArchEdgeSpec {
  id: string;
  source: string;
  target: string;
  label?: string;
}

export interface ArchSubEvent {
  startFrame: number;
  endFrame: number;
  activeNodes?: string[];
  activeEdges?: string[];
}

export interface ArchStep {
  startFrame: number;
  endFrame: number;
  caption: string;
  activeNodes: string[];
  activeEdges: string[];
  cameraFocus?: "overview" | string; // "overview" or a node id
  subEvents?: ArchSubEvent[];
}

export interface ArchFlowProps {
  title: string;
  subtitle?: string;
  provenance: ProvenanceTag;
  nodes: ArchNodeSpec[];
  edges: ArchEdgeSpec[];
  steps: ArchStep[];
}

interface ComputedLayout {
  width: number;
  height: number;
  nodes: Record<string, { x: number; y: number; width: number; height: number }>;
  edges: Record<string, { path: string; labelX: number; labelY: number }>;
}

function buildRoundedOrthoPath(points: { x: number; y: number }[], radius = 12): string {
  if (points.length < 2) return "";
  if (points.length === 2) {
    return `M ${points[0].x} ${points[0].y} L ${points[1].x} ${points[1].y}`;
  }
  let d = `M ${points[0].x} ${points[0].y}`;
  for (let i = 1; i < points.length - 1; i++) {
    const prev = points[i - 1];
    const curr = points[i];
    const next = points[i + 1];
    const dx1 = curr.x - prev.x;
    const dy1 = curr.y - prev.y;
    const dx2 = next.x - curr.x;
    const dy2 = next.y - curr.y;
    const len1 = Math.hypot(dx1, dy1);
    const len2 = Math.hypot(dx2, dy2);
    const r = Math.min(radius, len1 / 2, len2 / 2);
    if (r < 1) {
      d += ` L ${curr.x} ${curr.y}`;
      continue;
    }
    const p1x = curr.x - (dx1 / len1) * r;
    const p1y = curr.y - (dy1 / len1) * r;
    const p2x = curr.x + (dx2 / len2) * r;
    const p2y = curr.y + (dy2 / len2) * r;
    d += ` L ${p1x} ${p1y} Q ${curr.x} ${curr.y} ${p2x} ${p2y}`;
  }
  const last = points[points.length - 1];
  d += ` L ${last.x} ${last.y}`;
  return d;
}

export const ArchFlowScene: React.FC<ArchFlowProps> = ({
  title,
  subtitle,
  provenance,
  nodes,
  edges,
  steps,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const [layout, setLayout] = useState<ComputedLayout | null>(null);
  const [handle] = useState(() => delayRender("elk-layout"));

  useEffect(() => {
    let cancelled = false;
    const elk = new ELK();
    const graph: ElkNode = {
      id: "root",
      layoutOptions: {
        "elk.algorithm": "layered",
        "elk.direction": "RIGHT",
        "elk.edgeRouting": "ORTHOGONAL",
        "elk.spacing.nodeNode": "52",
        "elk.layered.spacing.nodeNodeBetweenLayers": "84",
        "elk.layered.spacing.edgeNodeBetweenLayers": "36",
        "elk.padding": "[top=36,left=36,bottom=36,right=36]",
      },
      children: nodes.map((n) => {
        const longest = Math.max(n.label.length, (n.subtitle || "").length);
        const w = Math.max(210, Math.min(310, longest * 10 + 76));
        return { id: n.id, width: w, height: 84 };
      }),
      edges: edges.map((e) => ({
        id: e.id,
        sources: [e.source],
        targets: [e.target],
      })) as ElkExtendedEdge[],
    };

    elk
      .layout(graph)
      .then((res) => {
        if (cancelled) return;
        const nodeMap: ComputedLayout["nodes"] = {};
        for (const c of res.children ?? []) {
          nodeMap[c.id] = {
            x: c.x ?? 0,
            y: c.y ?? 0,
            width: c.width ?? 220,
            height: c.height ?? 84,
          };
        }
        const edgeMap: ComputedLayout["edges"] = {};
        for (const e of res.edges ?? []) {
          const sec = e.sections?.[0];
          if (!sec) continue;
          const pts = [sec.startPoint, ...(sec.bendPoints ?? []), sec.endPoint];
          const midIdx = Math.floor(pts.length / 2);
          const midA = pts[Math.max(0, midIdx - 1)];
          const midB = pts[midIdx];
          edgeMap[e.id] = {
            path: buildRoundedOrthoPath(pts, 12),
            labelX: (midA.x + midB.x) / 2,
            labelY: (midA.y + midB.y) / 2 - 12,
          };
        }
        setLayout({
          width: res.width ?? 1200,
          height: res.height ?? 500,
          nodes: nodeMap,
          edges: edgeMap,
        });
        continueRender(handle);
      })
      .catch(() => {
        if (!cancelled) continueRender(handle);
      });

    return () => {
      cancelled = true;
    };
  }, [nodes, edges, handle]);

  const activeIdx = Math.max(
    0,
    steps.findIndex((s) => frame >= s.startFrame && frame <= s.endFrame)
  );
  const step = steps[activeIdx] ?? steps[0];
  const activeSub = step.subEvents?.find((e) => frame >= e.startFrame && frame <= e.endFrame);
  const stepActiveNodes =
    activeSub?.activeNodes && activeSub.activeNodes.length > 0
      ? activeSub.activeNodes
      : step.activeNodes;
  const stepActiveEdges =
    activeSub?.activeEdges && activeSub.activeEdges.length > 0
      ? activeSub.activeEdges
      : step.activeEdges;
  const prevStep = steps[Math.max(0, activeIdx - 1)];
  const stepAge = Math.max(0, frame - step.startFrame);

  const stageW = 1776;
  const stageH = 740;

  // Compute overview fit scale + purposeful camera focus
  const baseScale = useMemo(() => {
    if (!layout) return 1;
    return Math.min((stageW - 32) / layout.width, (stageH - 32) / layout.height, 1.15);
  }, [layout]);

  const getCameraForFocus = (focus?: string) => {
    if (!layout || !focus || focus === "overview" || !layout.nodes[focus]) {
      return { scale: baseScale, tx: 0, ty: 0 };
    }
    const n = layout.nodes[focus];
    const cx = n.x + n.width / 2;
    const cy = n.y + n.height / 2;
    const graphCx = layout.width / 2;
    const graphCy = layout.height / 2;
    const zoomScale = Math.min(baseScale * 1.24, 1.32);
    return {
      scale: zoomScale,
      tx: (graphCx - cx) * zoomScale * 0.65,
      ty: (graphCy - cy) * zoomScale * 0.65,
    };
  };

  const targetCam = getCameraForFocus(step.cameraFocus);
  const prevCam = getCameraForFocus(prevStep?.cameraFocus);
  const camSpring = spring({ frame: stepAge, fps, config: SPRING_PRESETS.camera });
  const camScale = activeIdx === 0 ? targetCam.scale : interpolate(camSpring, [0, 1], [prevCam.scale, targetCam.scale]);
  const camTx = activeIdx === 0 ? targetCam.tx : interpolate(camSpring, [0, 1], [prevCam.tx, targetCam.tx]);
  const camTy = activeIdx === 0 ? targetCam.ty : interpolate(camSpring, [0, 1], [prevCam.ty, targetCam.ty]);

  const packetT = interpolate(stepAge, [6, 52], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <StageShell title={title} subtitle={subtitle} provenance={provenance} caption={step.caption}>
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          overflow: "hidden",
        }}
      >
        {layout && (
          <div
            style={{
              position: "relative",
              width: layout.width,
              height: layout.height,
              flexShrink: 0,
              transform: `translate(${camTx}px, ${camTy}px) scale(${camScale})`,
              transformOrigin: "center center",
            }}
          >
            {/* SVG Edges + Animated Data Packets */}
            <svg
              width={layout.width}
              height={layout.height}
              style={{ position: "absolute", inset: 0, overflow: "visible" }}
            >
              <defs>
                <marker
                  id="arrow-dim"
                  markerWidth="10"
                  markerHeight="10"
                  refX="8"
                  refY="5"
                  orient="auto"
                >
                  <path d="M 0 1 L 9 5 L 0 9 z" fill={COLORS.border} />
                </marker>
                <marker
                  id="arrow-active"
                  markerWidth="10"
                  markerHeight="10"
                  refX="8"
                  refY="5"
                  orient="auto"
                >
                  <path d="M 0 1 L 9 5 L 0 9 z" fill={COLORS.active} />
                </marker>
              </defs>

              {edges.map((e) => {
                const geom = layout.edges[e.id];
                if (!geom) return null;
                const isActive = stepActiveEdges.includes(e.id);
                const len = getLength(geom.path);
                const pt = isActive ? getPointAtLength(geom.path, len * packetT) : null;

                return (
                  <g key={e.id} opacity={stepActiveEdges.length === 0 || isActive ? 1 : 0.25}>
                    <path
                      d={geom.path}
                      fill="none"
                      stroke={isActive ? COLORS.active : COLORS.border}
                      strokeWidth={isActive ? 3 : 2}
                      markerEnd={isActive ? "url(#arrow-active)" : "url(#arrow-dim)"}
                    />
                    {pt && (
                      <circle cx={pt.x} cy={pt.y} r={6} fill={COLORS.dataPacket} />
                    )}
                    {e.label && (
                      <text
                        x={geom.labelX}
                        y={geom.labelY}
                        textAnchor="middle"
                        fill={isActive ? COLORS.textPrimary : COLORS.textMuted}
                        fontSize={13}
                        fontFamily={FONT_FAMILY.mono}
                      >
                        {e.label}
                      </text>
                    )}
                  </g>
                );
              })}
            </svg>

            {/* Node Cards */}
            {nodes.map((n) => {
              const box = layout.nodes[n.id];
              if (!box) return null;
              const isActive = stepActiveNodes.length === 0 || stepActiveNodes.includes(n.id);
              const accent = n.accent ?? COLORS.input;
              const isPrimaryFocus = step.cameraFocus === n.id || stepActiveNodes.includes(n.id);

              return (
                <div
                  key={n.id}
                  style={{
                    position: "absolute",
                    left: box.x,
                    top: box.y,
                    width: box.width,
                    height: box.height,
                    backgroundColor: isPrimaryFocus ? COLORS.surfaceElevated : COLORS.surface,
                    border: `1.5px solid ${isPrimaryFocus ? accent : COLORS.border}`,
                    borderRadius: RADII.md,
                    boxShadow: SHADOWS.card,
                    padding: "14px 18px",
                    boxSizing: "border-box",
                    display: "flex",
                    alignItems: "center",
                    gap: 14,
                    opacity: isActive ? 1 : 0.32,
                  }}
                >
                  <div
                    style={{
                      width: 40,
                      height: 40,
                      borderRadius: RADII.sm,
                      backgroundColor: `${accent}1A`,
                      border: `1px solid ${accent}44`,
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      flexShrink: 0,
                    }}
                  >
                    <AssetIcon kind={n.kind ?? "module"} size={20} color={accent} />
                  </div>
                  <div style={{ minWidth: 0 }}>
                    <div
                      style={{
                        ...TYPE_SCALE.cardTitle,
                        fontSize: 18,
                        color: COLORS.textPrimary,
                        whiteSpace: "nowrap",
                        overflow: "hidden",
                        textOverflow: "ellipsis",
                      }}
                    >
                      {n.label}
                    </div>
                    {n.subtitle && (
                      <div
                        style={{
                          ...TYPE_SCALE.cardSub,
                          fontSize: 13,
                          fontFamily: FONT_FAMILY.mono,
                          color: COLORS.textSecondary,
                          whiteSpace: "nowrap",
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                        }}
                      >
                        {n.subtitle}
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </StageShell>
  );
};
