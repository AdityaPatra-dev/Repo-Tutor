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
          <div style={{ ...TYPE_SCALE.h2, fontSize: 22, fontWeight: 400, color: COLORS.textSecondary }}>
            {tagline}
          </div>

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

        {/* Right: Annotated Repository Tree ("Which file is where") */}
        <div
          style={{
            backgroundColor: COLORS.surface,
            border: `1px solid ${COLORS.border}`,
            borderRadius: RADII.lg,
            padding: SPACING.lg,
            boxShadow: SHADOWS.card,
            display: "flex",
            flexDirection: "column",
            gap: 10,
          }}
        >
          <div style={{ ...TYPE_SCALE.badge, color: COLORS.input, fontFamily: FONT_FAMILY.mono, marginBottom: 4 }}>
            REPOSITORY STRUCTURE & ENTRY POINTS
          </div>
          {treeItems.map((item, idx) => {
            const itemSpring = spring({
              frame: Math.max(0, frame - 8 - idx * 8),
              fps,
              config: SPRING_PRESETS.snappy,
            });
            const isActive = activeTreeIdx === -1 ? Boolean(item.highlight) : activeTreeIdx === idx;
            const dimmed = activeTreeIdx !== -1 && !isActive;

            return (
              <div
                key={item.path}
                style={{
                  backgroundColor: isActive ? COLORS.surfaceElevated : COLORS.surfaceCode,
                  border: `1.5px solid ${isActive ? COLORS.borderActive : COLORS.borderSubtle}`,
                  borderRadius: RADII.sm,
                  padding: "12px 16px",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 16,
                  opacity: itemSpring * (dimmed ? 0.48 : 1),
                  transform: `translateX(${interpolate(itemSpring, [0, 1], [18, 0])}px)`,
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                  <AssetIcon
                    kind={item.kind ?? "file"}
                    size={18}
                    color={isActive ? COLORS.input : COLORS.textSecondary}
                  />
                  <span style={{ fontFamily: FONT_FAMILY.mono, fontSize: 17, color: COLORS.textPrimary }}>
                    {item.path}
                  </span>
                </div>
                <span style={{ fontSize: 15, color: isActive ? COLORS.textPrimary : COLORS.textSecondary }}>
                  {item.role}
                </span>
              </div>
            );
          })}
        </div>
      </div>
    </StageShell>
  );
};
