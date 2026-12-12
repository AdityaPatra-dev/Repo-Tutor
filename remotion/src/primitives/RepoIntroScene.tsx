import React, { useState } from "react";
import { Img, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { StageShell, ProvenanceTag } from "../design/StageShell";
import { AssetIcon, AssetKind } from "../design/AssetIcon";
import {
  COLORS,
  FONT_FAMILY,
  RADII,
  SHADOWS,
  SPACING,
  SPRING_PRESETS,
  TYPE_SCALE,
} from "../design/tokens";

export interface RepoTreeItem {
  path: string;
  role: string;
  kind?: AssetKind;
  langTag?: string;
  depth?: number;
  highlight?: boolean;
}

export interface RepoIntroStep {
  startFrame: number;
  endFrame: number;
  activeIndex: number;
  caption: string;
}

export interface RepoIntroProps {
  repoName: string;
  tagline: string;
  repoUrl?: string;
  previewImageUrl?: string;
  techStack?: string[];
  provenance: ProvenanceTag;
  cliCommand: string;
  treeItems: RepoTreeItem[];
  caption: string;
  steps?: RepoIntroStep[];
}

export const RepoIntroScene: React.FC<RepoIntroProps> = ({
  repoName,
  tagline,
  repoUrl,
  previewImageUrl,
  techStack,
  provenance,
  cliCommand,
  treeItems,
  caption,
  steps,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const [imgFailed, setImgFailed] = useState(false);

  const activeStep =
    steps && steps.length > 0
      ? steps.find((s) => frame >= s.startFrame && frame <= s.endFrame) ?? steps[0]
      : null;

  const activeTreeIdx = activeStep ? activeStep.activeIndex : -1;
  const displayCaption = activeStep ? activeStep.caption : caption;

  const heroEnter = spring({ frame, fps, config: SPRING_PRESETS.smooth });
  const typedChars = Math.floor(
    interpolate(frame, [15, 70], [0, cliCommand.length], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    })
  );

  return (
    <StageShell
      title={repoName}
      subtitle={repoUrl || "Repository Overview"}
      provenance={provenance}
      caption={displayCaption}
    >
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "0.95fr 1.05fr",
          gap: SPACING.xl,
          height: "100%",
          alignItems: "center",
        }}
      >
        {/* Left: Repo Identity, Preview Card & CLI */}
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            gap: SPACING.md,
            opacity: heroEnter,
            transform: `translateY(${interpolate(heroEnter, [0, 1], [16, 0])}px)`,
          }}
        >
          {repoUrl && (
            <div
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 10,
                alignSelf: "flex-start",
                backgroundColor: COLORS.surfaceElevated,
                border: `1px solid ${COLORS.borderActive}55`,
                borderRadius: RADII.pill,
                padding: "7px 16px",
                fontFamily: FONT_FAMILY.mono,
                fontSize: 14,
                color: COLORS.input,
              }}
            >
              <AssetIcon kind="git" size={15} color={COLORS.input} />
              <span>{repoUrl}</span>
            </div>
          )}

          <div style={{ ...TYPE_SCALE.h1, fontSize: 48, color: COLORS.textPrimary }}>{repoName}</div>
          <div style={{ ...TYPE_SCALE.h2, fontSize: 21, fontWeight: 400, color: COLORS.textSecondary }}>
            {tagline}
          </div>

          {techStack && techStack.length > 0 && (
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
              {techStack.slice(0, 6).map((tech) => {
                const tLow = tech.toLowerCase();
                const dotColor = tLow.includes("python")
                  ? "#3B82F6"
                  : tLow.includes("java") && !tLow.includes("script")
                  ? "#F97316"
                  : tLow.includes("script") || tLow.includes("ts")
                  ? "#EAB308"
                  : tLow.includes("docker")
                  ? "#06B6D4"
                  : tLow.includes("fast")
                  ? "#10B981"
                  : COLORS.dataPacket;
                return (
                  <div
                    key={tech}
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: 7,
                      backgroundColor: COLORS.surfaceElevated,
                      border: `1px solid ${dotColor}55`,
                      borderRadius: RADII.pill,
                      padding: "5px 12px",
                      fontFamily: FONT_FAMILY.mono,
                      fontSize: 13,
                      color: COLORS.textPrimary,
                    }}
                  >
                    <span style={{ width: 8, height: 8, borderRadius: 99, backgroundColor: dotColor }} />
                    <span>{tech}</span>
                  </div>
                );
              })}
            </div>
          )}

          {previewImageUrl && !imgFailed && (
            <div
              style={{
                borderRadius: RADII.md,
                overflow: "hidden",
                border: `1px solid ${COLORS.border}`,
                boxShadow: SHADOWS.card,
                width: "100%",
                maxWidth: 640,
                backgroundColor: "#ffffff",
              }}
            >
              <Img
                src={previewImageUrl}
                onError={() => setImgFailed(true)}
                style={{ width: "100%", height: "auto", aspectRatio: "2 / 1", objectFit: "contain", display: "block" }}
              />
            </div>
          )}

          <div
            style={{
              backgroundColor: COLORS.surfaceCode,
              border: `1px solid ${COLORS.border}`,
              borderRadius: RADII.md,
              padding: "16px 20px",
              boxShadow: SHADOWS.card,
              display: "flex",
              alignItems: "center",
              gap: 14,
              fontFamily: FONT_FAMILY.mono,
              fontSize: 18,
            }}
          >
            <AssetIcon kind="terminal" size={20} color={COLORS.success} />
            <span style={{ color: COLORS.textMuted }}>$</span>
            <span style={{ color: COLORS.textPrimary }}>
              {cliCommand.slice(0, typedChars)}
              {frame % 24 < 12 ? "▋" : ""}
            </span>
          </div>
        </div>

        {/* Right: Nested Repository Tree ("What is inside what") */}
        <div
          style={{
            backgroundColor: COLORS.surface,
            border: `1px solid ${COLORS.border}`,
            borderRadius: RADII.lg,
            padding: "20px 24px",
            boxShadow: SHADOWS.card,
            display: "flex",
            flexDirection: "column",
            gap: 6,
            maxHeight: 680,
            overflow: "hidden",
          }}
        >
          <div style={{ ...TYPE_SCALE.badge, color: COLORS.input, fontFamily: FONT_FAMILY.mono, marginBottom: 4 }}>
            REPOSITORY TREE & CONTENTS
          </div>
          {treeItems.map((item, idx) => {
            const depth = item.depth ?? 0;
            const itemSpring = spring({
              frame: Math.max(0, frame - 6 - idx * 5),
              fps,
              config: SPRING_PRESETS.snappy,
            });
            const isActive = activeTreeIdx === -1 ? Boolean(item.highlight) : activeTreeIdx === idx;
            const dimmed = activeTreeIdx !== -1 && !isActive && depth === 0;

            return (
              <div
                key={`${idx}-${item.path}`}
                style={{
                  marginLeft: depth * 28,
                  backgroundColor: isActive ? COLORS.surfaceElevated : depth > 0 ? "transparent" : COLORS.surfaceCode,
                  border: depth > 0 && !isActive
                    ? `1px solid ${COLORS.borderSubtle}`
                    : `1.5px solid ${isActive ? COLORS.borderActive : COLORS.borderSubtle}`,
                  borderRadius: RADII.sm,
                  padding: depth > 0 ? "7px 12px" : "9px 14px",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 12,
                  opacity: itemSpring * (dimmed ? 0.55 : 1),
                  transform: `translateX(${interpolate(itemSpring, [0, 1], [14, 0])}px)`,
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 10, minWidth: 0 }}>
                  {depth > 0 && (
                    <span style={{ color: COLORS.textMuted, fontFamily: FONT_FAMILY.mono, fontSize: 13 }}>└─</span>
                  )}
                  <AssetIcon
                    kind={item.kind ?? "file"}
                    size={depth > 0 ? 15 : 17}
                    color={isActive ? COLORS.input : depth > 0 ? COLORS.textMuted : COLORS.textSecondary}
                  />
                  <span
                    style={{
                      fontFamily: FONT_FAMILY.mono,
                      fontSize: depth > 0 ? 14 : 16,
                      color: isActive ? COLORS.textPrimary : depth > 0 ? COLORS.textSecondary : COLORS.textPrimary,
                      whiteSpace: "nowrap",
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                    }}
                  >
                    {item.path}
                  </span>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 8, flexShrink: 0 }}>
                  {item.langTag && (
                    <span
                      style={{
                        fontFamily: FONT_FAMILY.mono,
                        fontSize: 11,
                        fontWeight: 600,
                        padding: "2px 7px",
                        borderRadius: 5,
                        backgroundColor: `${COLORS.input}1A`,
                        border: `1px solid ${COLORS.input}44`,
                        color: COLORS.input,
                      }}
                    >
                      {item.langTag}
                    </span>
                  )}
                  <span
                    style={{
                      fontSize: depth > 0 ? 13 : 14,
                      color: isActive ? COLORS.textPrimary : COLORS.textMuted,
                      whiteSpace: "nowrap",
                    }}
                  >
                    {item.role}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </StageShell>
  );
};
