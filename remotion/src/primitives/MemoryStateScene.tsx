import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { StageShell, ProvenanceTag } from "../design/StageShell";
import {
  COLORS,
  FONT_FAMILY,
  RADII,
  SHADOWS,
  SPACING,
  SPRING_PRESETS,
  TYPE_SCALE,
} from "../design/tokens";

export interface StackFrameVar {
  name: string;
  refId?: string;
  inlineValue?: string;
  accent?: string;
}

export interface HeapObjectSpec {
  id: string;
  typeLabel: string;
  entries: { key: string; value: string; changed?: boolean }[];
}

export interface MemoryStep {
  startFrame: number;
  endFrame: number;
  caption: string;
  stackVars: StackFrameVar[];
  heapObjects: HeapObjectSpec[];
}

export interface MemoryStateProps {
  title: string;
  subtitle?: string;
  provenance: ProvenanceTag;
  steps: MemoryStep[];
}

export const MemoryStateScene: React.FC<MemoryStateProps> = ({
  title,
  subtitle,
  provenance,
  steps,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const activeIdx = Math.max(
    0,
    steps.findIndex((s) => frame >= s.startFrame && frame <= s.endFrame)
  );
  const step = steps[activeIdx] ?? steps[0];
  const stepAge = Math.max(0, frame - step.startFrame);

  const reveal = spring({
    frame: stepAge,
    fps,
    config: SPRING_PRESETS.smooth,
  });

  // Compute reference arrow coordinates in a fixed 1560x640 stage
  const stackX = 430;
  const heapX = 820;
  const varTopOffset = 94;
  const varRowHeight = 68;
  const heapTopOffset = 68;
  const heapCardHeight = 164;

  return (
    <StageShell title={title} subtitle={subtitle} provenance={provenance} caption={step.caption}>
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        <div style={{ position: "relative", width: 1560, height: 640 }}>
          {/* SVG Reference Arrows */}
          <svg width={1560} height={640} style={{ position: "absolute", inset: 0, pointerEvents: "none" }}>
            <defs>
              <marker id="mem-arrow" markerWidth="10" markerHeight="10" refX="8" refY="5" orient="auto">
                <path d="M 0 1 L 9 5 L 0 9 z" fill={COLORS.dataPacket} />
              </marker>
            </defs>
            {step.stackVars.map((v, vIdx) => {
              if (!v.refId) return null;
              const hIdx = step.heapObjects.findIndex((h) => h.id === v.refId);
              if (hIdx === -1) return null;
              const y1 = varTopOffset + vIdx * varRowHeight + 24;
              const y2 = heapTopOffset + hIdx * (heapCardHeight + 24) + 46;
              const midX = (stackX + heapX) / 2;
              return (
                <path
                  key={`ref-${v.name}-${v.refId}`}
                  d={`M ${stackX} ${y1} C ${midX} ${y1}, ${midX} ${y2}, ${heapX} ${y2}`}
                  fill="none"
                  stroke={v.accent ?? COLORS.dataPacket}
                  strokeWidth={2.5}
                  markerEnd="url(#mem-arrow)"
                  opacity={interpolate(reveal, [0, 1], [0.4, 1])}
                />
              );
            })}
          </svg>

          {/* Left Column: Stack Variables */}
          <div
            style={{
              position: "absolute",
              left: 40,
              top: 24,
              width: 390,
              backgroundColor: COLORS.surface,
              border: `1px solid ${COLORS.border}`,
              borderRadius: RADII.lg,
              padding: SPACING.md,
              boxShadow: SHADOWS.card,
              boxSizing: "border-box",
            }}
          >
            <div style={{ ...TYPE_SCALE.badge, color: COLORS.input, fontFamily: FONT_FAMILY.mono, marginBottom: 16 }}>
              STACK · LOCAL VARIABLES
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              {step.stackVars.map((v) => (
                <div
                  key={v.name}
                  style={{
                    height: 54,
                    backgroundColor: COLORS.surfaceElevated,
                    border: `1px solid ${v.accent ? `${v.accent}66` : COLORS.borderSubtle}`,
                    borderRadius: RADII.sm,
                    padding: "0 16px",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    fontFamily: FONT_FAMILY.mono,
                    fontSize: 17,
                  }}
                >
                  <span style={{ color: COLORS.textPrimary }}>{v.name}</span>
                  <span style={{ color: v.refId ? COLORS.dataPacket : COLORS.success }}>
                    {v.refId ? `→ ${v.refId}` : v.inlineValue}
                  </span>
                </div>
              ))}
            </div>
          </div>

          {/* Right Column: Heap Objects */}
          <div
            style={{
              position: "absolute",
              left: heapX,
              top: 24,
              width: 680,
              display: "flex",
              flexDirection: "column",
              gap: 24,
            }}
          >
            <div style={{ ...TYPE_SCALE.badge, color: COLORS.dataPacket, fontFamily: FONT_FAMILY.mono }}>
              HEAP · OBJECTS & REFERENCES
            </div>
            {step.heapObjects.map((obj) => (
              <div
                key={obj.id}
                style={{
                  backgroundColor: COLORS.surface,
                  border: `1.5px solid ${COLORS.border}`,
                  borderRadius: RADII.lg,
                  padding: "16px 22px",
                  boxShadow: SHADOWS.card,
                }}
              >
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    marginBottom: 12,
                    fontFamily: FONT_FAMILY.mono,
                  }}
                >
                  <span style={{ fontSize: 16, fontWeight: 600, color: COLORS.textPrimary }}>{obj.id}</span>
                  <span style={{ fontSize: 13, color: COLORS.textSecondary }}>{obj.typeLabel}</span>
                </div>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(2, 1fr)", gap: 10 }}>
                  {obj.entries.map((e) => (
                    <div
                      key={e.key}
                      style={{
                        backgroundColor: COLORS.surfaceElevated,
                        border: `1px solid ${e.changed ? `${COLORS.success}66` : COLORS.borderSubtle}`,
                        borderRadius: RADII.sm,
                        padding: "8px 12px",
                        fontFamily: FONT_FAMILY.mono,
                        fontSize: 15,
                        display: "flex",
                        justifyContent: "space-between",
                      }}
                    >
                      <span style={{ color: COLORS.textSecondary }}>{e.key}:</span>
                      <span style={{ color: e.changed ? COLORS.success : COLORS.textPrimary }}>{e.value}</span>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </StageShell>
  );
};
