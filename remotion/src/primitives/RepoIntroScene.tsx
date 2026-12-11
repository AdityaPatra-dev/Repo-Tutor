import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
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

export interface RepoIntroProps {
  repoName: string;
  tagline: string;
  provenance: ProvenanceTag;
  cliCommand: string;
  treeItems: RepoTreeItem[];
  caption: string;
}

export const RepoIntroScene: React.FC<RepoIntroProps> = ({
  repoName,
  tagline,
  provenance,
  cliCommand,
  treeItems,
  caption,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const heroEnter = spring({ frame, fps, config: SPRING_PRESETS.smooth });
  const typedChars = Math.floor(
    interpolate(frame, [20, 75], [0, cliCommand.length], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    })
  );

  return (
    <StageShell title={repoName} subtitle="Repository Overview" provenance={provenance} caption={caption}>
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "0.95fr 1.05fr",
          gap: SPACING.xl,
          height: "100%",
          alignItems: "center",
        }}
      >
        {/* Left: Hook & Quickstart CLI */}
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            gap: SPACING.lg,
            opacity: heroEnter,
            transform: `translateY(${interpolate(heroEnter, [0, 1], [16, 0])}px)`,
          }}
        >
          <div style={{ ...TYPE_SCALE.h1, fontSize: 52, color: COLORS.textPrimary }}>{repoName}</div>
          <div style={{ ...TYPE_SCALE.h2, fontSize: 26, fontWeight: 400, color: COLORS.textSecondary }}>
            {tagline}
          </div>

          <div
            style={{
              backgroundColor: COLORS.surfaceCode,
              border: `1px solid ${COLORS.border}`,
              borderRadius: RADII.md,
              padding: "18px 22px",
              boxShadow: SHADOWS.card,
              display: "flex",
              alignItems: "center",
              gap: 14,
              fontFamily: FONT_FAMILY.mono,
              fontSize: 19,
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

        {/* Right: Annotated Key Files */}
        <div
          style={{
            backgroundColor: COLORS.surface,
            border: `1px solid ${COLORS.border}`,
            borderRadius: RADII.lg,
            padding: SPACING.lg,
            boxShadow: SHADOWS.card,
            display: "flex",
            flexDirection: "column",
            gap: 12,
          }}
        >
          <div style={{ ...TYPE_SCALE.badge, color: COLORS.input, fontFamily: FONT_FAMILY.mono, marginBottom: 4 }}>
            KEY ENTRY POINTS
          </div>
          {treeItems.map((item, idx) => {
            const itemSpring = spring({
              frame: Math.max(0, frame - 12 - idx * 10),
              fps,
              config: SPRING_PRESETS.snappy,
            });
            return (
              <div
                key={item.path}
                style={{
                  backgroundColor: item.highlight ? COLORS.surfaceElevated : COLORS.surfaceCode,
                  border: `1px solid ${item.highlight ? COLORS.borderActive : COLORS.borderSubtle}`,
                  borderRadius: RADII.sm,
                  padding: "14px 18px",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 16,
                  opacity: itemSpring,
                  transform: `translateX(${interpolate(itemSpring, [0, 1], [18, 0])}px)`,
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                  <AssetIcon
                    kind={item.kind ?? "file"}
                    size={18}
                    color={item.highlight ? COLORS.input : COLORS.textSecondary}
                  />
                  <span style={{ fontFamily: FONT_FAMILY.mono, fontSize: 17, color: COLORS.textPrimary }}>
                    {item.path}
                  </span>
                </div>
                <span style={{ fontSize: 15, color: COLORS.textSecondary }}>{item.role}</span>
              </div>
            );
          })}
        </div>
      </div>
    </StageShell>
  );
};
