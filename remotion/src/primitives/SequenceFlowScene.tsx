import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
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

export interface SequenceActor {
  id: string;
  label: string;
  subtitle?: string;
  kind?: AssetKind;
  accent?: string;
}

export interface SequenceMessage {
  id: string;
  from: string;
  to: string;
  label: string;
  kind?: "request" | "response" | "async";
  startFrame: number;
  durationFrames?: number;
  caption: string;
}

export interface SequenceFlowProps {
  title: string;
  subtitle?: string;
  provenance: ProvenanceTag;
  actors: SequenceActor[];
  messages: SequenceMessage[];
}

export const SequenceFlowScene: React.FC<SequenceFlowProps> = ({
  title,
  subtitle,
  provenance,
  actors,
  messages,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const stageW = 1600;
  const stageH = 680;
  const colWidth = stageW / Math.max(1, actors.length);
  const headerY = 20;
  const lifelineTop = 104;
  const lifelineBottom = stageH - 20;

  const actorX = (id: string) => {
    const idx = actors.findIndex((a) => a.id === id);
    return (idx === -1 ? 0 : idx) * colWidth + colWidth / 2;
  };

  // Determine current active message for caption
  const visibleMessages = messages.filter((m) => frame >= m.startFrame);
  const currentMsg = visibleMessages[visibleMessages.length - 1] ?? messages[0];

  const rowSpacing = Math.min(82, (lifelineBottom - lifelineTop - 40) / Math.max(1, messages.length));

  return (
    <StageShell
      title={title}
      subtitle={subtitle}
      provenance={provenance}
      caption={currentMsg?.caption}
    >
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        <div style={{ position: "relative", width: stageW, height: stageH }}>
          {/* SVG Lifelines & Animated Messages */}
          <svg width={stageW} height={stageH} style={{ position: "absolute", inset: 0 }}>
            <defs>
              <marker id="seq-arrow-req" markerWidth="10" markerHeight="10" refX="8" refY="5" orient="auto">
                <path d="M 0 1 L 9 5 L 0 9 z" fill={COLORS.input} />
              </marker>
              <marker id="seq-arrow-res" markerWidth="10" markerHeight="10" refX="8" refY="5" orient="auto">
                <path d="M 0 1 L 9 5 L 0 9 z" fill={COLORS.success} />
              </marker>
              <marker id="seq-arrow-dim" markerWidth="10" markerHeight="10" refX="8" refY="5" orient="auto">
                <path d="M 0 1 L 9 5 L 0 9 z" fill={COLORS.borderActive} />
              </marker>
            </defs>

            {/* Vertical lifelines */}
            {actors.map((a) => {
              const x = actorX(a.id);
              const isInvolved =
                currentMsg && (currentMsg.from === a.id || currentMsg.to === a.id);
              return (
                <line
                  key={`line-${a.id}`}
                  x1={x}
                  y1={lifelineTop}
                  x2={x}
                  y2={lifelineBottom}
                  stroke={isInvolved ? COLORS.borderActive : COLORS.borderSubtle}
                  strokeWidth={2}
                  strokeDasharray="6 6"
                />
              );
            })}

            {/* Horizontal messages */}
            {messages.map((m, idx) => {
              if (frame < m.startFrame) return null;
              const age = frame - m.startFrame;
              const dur = m.durationFrames ?? 24;
              const progress = spring({
                frame: age,
                fps,
                config: SPRING_PRESETS.snappy,
                durationInFrames: dur,
              });

              const x1 = actorX(m.from);
              const x2 = actorX(m.to);
              const y = lifelineTop + 36 + idx * rowSpacing;
              const currX2 = interpolate(progress, [0, 1], [x1, x2]);
              const isCurrent = currentMsg?.id === m.id;
              const isSelf = m.from === m.to;

              const color =
                m.kind === "response"
                  ? COLORS.success
                  : m.kind === "async"
                  ? COLORS.dataPacket
                  : COLORS.input;

              const marker =
                !isCurrent
                  ? "url(#seq-arrow-dim)"
                  : m.kind === "response"
                  ? "url(#seq-arrow-res)"
                  : "url(#seq-arrow-req)";

              return (
                <g key={m.id} opacity={isCurrent ? 1 : 0.45}>
                  {isSelf ? (
                    <path
                      d={`M ${x1} ${y} H ${x1 + 76} V ${y + 28} H ${x1 + 4}`}
                      fill="none"
                      stroke={color}
                      strokeWidth={isCurrent ? 2.5 : 2}
                      markerEnd={marker}
                    />
                  ) : (
                    <line
                      x1={x1}
                      y1={y}
                      x2={currX2}
                      y2={y}
                      stroke={color}
                      strokeWidth={isCurrent ? 2.5 : 2}
                      strokeDasharray={m.kind === "response" || m.kind === "async" ? "6 4" : undefined}
                      markerEnd={marker}
                    />
                  )}
                  <g
                    transform={`translate(${isSelf ? x1 + 88 : (x1 + x2) / 2}, ${y - 12})`}
                    opacity={interpolate(progress, [0.2, 0.8], [0, 1], {
                      extrapolateLeft: "clamp",
                      extrapolateRight: "clamp",
                    })}
                  >
                    <rect
                      x={isSelf ? 0 : -115}
                      y={-14}
                      width={230}
                      height={24}
                      rx={6}
                      fill={COLORS.surfaceElevated}
                      stroke={isCurrent ? color : COLORS.border}
                    />
                    <text
                      x={isSelf ? 115 : 0}
                      y={2}
                      textAnchor="middle"
                      fill={COLORS.textPrimary}
                      fontSize={13}
                      fontFamily={FONT_FAMILY.mono}
                    >
                      {m.label}
                    </text>
                  </g>
                </g>
              );
            })}
          </svg>

          {/* Actor Header Cards */}
          {actors.map((a) => {
            const x = actorX(a.id);
            const isInvolved =
              currentMsg && (currentMsg.from === a.id || currentMsg.to === a.id);
            const accent = a.accent ?? COLORS.input;

            return (
              <div
                key={a.id}
                style={{
                  position: "absolute",
                  left: x - 125,
                  top: headerY,
                  width: 250,
                  height: 76,
                  backgroundColor: isInvolved ? COLORS.surfaceElevated : COLORS.surface,
                  border: `1.5px solid ${isInvolved ? accent : COLORS.border}`,
                  borderRadius: RADII.md,
                  boxShadow: SHADOWS.card,
                  padding: "12px 16px",
                  boxSizing: "border-box",
                  display: "flex",
                  alignItems: "center",
                  gap: 12,
                }}
              >
                <AssetIcon kind={a.kind ?? "module"} size={20} color={accent} />
                <div style={{ minWidth: 0 }}>
                  <div style={{ ...TYPE_SCALE.cardTitle, fontSize: 17, color: COLORS.textPrimary }}>
                    {a.label}
                  </div>
                  {a.subtitle && (
                    <div
                      style={{
                        fontFamily: FONT_FAMILY.mono,
                        fontSize: 12,
                        color: COLORS.textSecondary,
                      }}
                    >
                      {a.subtitle}
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </StageShell>
  );
};
