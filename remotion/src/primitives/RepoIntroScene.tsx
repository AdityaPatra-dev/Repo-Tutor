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
  iconUri?: string;
  depth?: number;
  highlight?: boolean;
  children?: RepoTreeItem[];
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
  techStackIcons?: { name: string; iconUri?: string; triggerFrame?: number }[];
  languageBreakdown?: { name: string; percent: number; color: string }[];
  langBarTriggerFrame?: number;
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
  techStackIcons,
  languageBreakdown,
  langBarTriggerFrame,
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
  const activeStepAge = activeStep ? Math.max(0, frame - activeStep.startFrame) : frame;
  const displayCaption = activeStep ? activeStep.caption : caption;

  const heroEnter = spring({ frame, fps, config: SPRING_PRESETS.smooth });
  const typedChars = Math.floor(
    interpolate(frame, [15, 70], [0, cliCommand.length], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    })
  );

  const badges =
    techStackIcons && techStackIcons.length > 0
      ? techStackIcons
      : (techStack || []).map((name, i) => ({ name, iconUri: undefined, triggerFrame: 15 + i * 12 }));

  const lastBadgeFrame = badges.reduce((mx, b) => Math.max(mx, b.triggerFrame ?? 15), 24);
  const langTrigger = langBarTriggerFrame ?? (lastBadgeFrame + 24);
  const langBarReveal = spring({
    frame: Math.max(0, frame - langTrigger),
    fps,
    config: SPRING_PRESETS.smooth,
  });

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
        {/* Left: Repo Identity, Tech Stack Icons, Preview Card & CLI */}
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

          {badges.length > 0 && (
            <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
              {badges.slice(0, 6).map((badge, bIdx) => {
                const startF = badge.triggerFrame ?? 15 + bIdx * 12;
                const pillPop = spring({
                  frame: Math.max(0, frame - startF),
                  fps,
                  config: SPRING_PRESETS.snappy,
                });
                if (frame < startF) return null;
                return (
                  <div
                    key={badge.name}
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: 10,
                      backgroundColor: COLORS.surfaceElevated,
                      border: `1.5px solid ${COLORS.borderActive}66`,
                      borderRadius: RADII.md,
                      padding: "10px 16px",
                      fontFamily: FONT_FAMILY.mono,
                      fontSize: 16,
                      fontWeight: 600,
                      color: COLORS.textPrimary,
                      boxShadow: SHADOWS.card,
                      opacity: pillPop,
                      transform: `scale(${interpolate(pillPop, [0, 1], [0.7, 1])})`,
                    }}
                  >
                    {badge.iconUri ? (
                      <Img src={badge.iconUri} style={{ width: 26, height: 26, objectFit: "contain" }} />
                    ) : (
                      <span style={{ width: 10, height: 10, borderRadius: 99, backgroundColor: COLORS.input }} />
                    )}
                    <span>{badge.name}</span>
                  </div>
                );
              })}
            </div>
          )}

          {languageBreakdown && languageBreakdown.length > 0 && (
            <div
              style={{
                display: "flex",
                flexDirection: "column",
                gap: 8,
                opacity: langBarReveal,
                transform: `translateY(${interpolate(langBarReveal, [0, 1], [8, 0])}px)`,
              }}
            >
              <div
                style={{
                  height: 10,
                  width: "100%",
                  borderRadius: RADII.pill,
                  overflow: "hidden",
                  display: "flex",
                  backgroundColor: COLORS.surfaceElevated,
                }}
              >
                {languageBreakdown.map((lang) => (
                  <div
                    key={lang.name}
                    style={{
                      width: `${lang.percent}%`,
                      height: "100%",
                      backgroundColor: lang.color,
                    }}
                  />
                ))}
              </div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "6px 16px", fontSize: 15, fontFamily: FONT_FAMILY.mono }}>
                {languageBreakdown.map((lang) => (
                  <div key={lang.name} style={{ display: "flex", alignItems: "center", gap: 6 }}>
                    <span style={{ width: 8, height: 8, borderRadius: 99, backgroundColor: lang.color }} />
                    <span style={{ color: COLORS.textPrimary, fontWeight: 600 }}>{lang.name}</span>
                    <span style={{ color: COLORS.textSecondary }}>{lang.percent}%</span>
                  </div>
                ))}
              </div>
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

        {/* Right: Accordion Folder Tree (expands open when spoken, collapses afterward) */}
        <div
          style={{
            backgroundColor: COLORS.surface,
            border: `1px solid ${COLORS.border}`,
            borderRadius: RADII.lg,
            padding: "20px 24px",
            boxShadow: SHADOWS.card,
            display: "flex",
            flexDirection: "column",
            gap: 8,
            maxHeight: 690,
            overflow: "hidden",
          }}
        >
          <div style={{ ...TYPE_SCALE.badge, color: COLORS.input, fontFamily: FONT_FAMILY.mono, marginBottom: 4 }}>
            REPOSITORY TREE & CONTENTS
          </div>
          {treeItems.map((item, idx) => {
            const itemSpring = spring({
              frame: Math.max(0, frame - 6 - idx * 5),
              fps,
              config: SPRING_PRESETS.snappy,
            });
            const isActive = activeTreeIdx === -1 ? Boolean(item.highlight) : activeTreeIdx === idx;
            const dimmed = activeTreeIdx !== -1 && !isActive;
            const hasChildren = Boolean(item.children && item.children.length > 0);
            const expandProgress =
              isActive && hasChildren
                ? spring({ frame: activeStepAge, fps, config: SPRING_PRESETS.smooth })
                : 0;

            return (
              <div key={`${idx}-${item.path}`} style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                <div
                  style={{
                    backgroundColor: isActive ? COLORS.surfaceElevated : COLORS.surfaceCode,
                    border: `1.5px solid ${isActive ? COLORS.borderActive : COLORS.borderSubtle}`,
                    borderRadius: RADII.sm,
                    padding: "10px 14px",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    gap: 12,
                    opacity: itemSpring * (dimmed ? 0.5 : 1),
                    transform: `translateX(${interpolate(itemSpring, [0, 1], [14, 0])}px)`,
                  }}
                >
                  <div style={{ display: "flex", alignItems: "center", gap: 10, minWidth: 0 }}>
                    {item.iconUri ? (
                      <Img src={item.iconUri} style={{ width: 18, height: 18, objectFit: "contain", flexShrink: 0 }} />
                    ) : (
                      <AssetIcon
                        kind={item.kind ?? "file"}
                        size={17}
                        color={isActive ? COLORS.input : COLORS.textSecondary}
                      />
                    )}
                    <span
                      style={{
                        fontFamily: FONT_FAMILY.mono,
                        fontSize: 18,
                        color: COLORS.textPrimary,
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
                          fontSize: 12,
                          fontWeight: 600,
                          padding: "3px 8px",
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
                        fontSize: 15,
                        color: isActive ? COLORS.textPrimary : COLORS.textMuted,
                        whiteSpace: "nowrap",
                      }}
                    >
                      {item.role}
                    </span>
                  </div>
                </div>

                {/* Expanded folder children — revealed only while this folder is active */}
                {isActive && hasChildren && (
                  <div
                    style={{
                      marginLeft: 24,
                      display: "flex",
                      flexDirection: "column",
                      gap: 5,
                      opacity: expandProgress,
                      maxHeight: interpolate(expandProgress, [0, 1], [0, 320]),
                      overflow: "hidden",
                    }}
                  >
                    {item.children!.map((child, cIdx) => {
                      const childPop = spring({
                        frame: Math.max(0, activeStepAge - cIdx * 4),
                        fps,
                        config: SPRING_PRESETS.snappy,
                      });
                      return (
                        <div
                          key={`${idx}-${cIdx}-${child.path}`}
                          style={{
                            backgroundColor: COLORS.surfaceCode,
                            border: `1px solid ${COLORS.border}`,
                            borderRadius: RADII.sm,
                            padding: "6px 12px",
                            display: "flex",
                            alignItems: "center",
                            justifyContent: "space-between",
                            gap: 10,
                            opacity: childPop,
                            transform: `translateX(${interpolate(childPop, [0, 1], [10, 0])}px)`,
                          }}
                        >
                          <div style={{ display: "flex", alignItems: "center", gap: 8, minWidth: 0 }}>
                            <span style={{ color: COLORS.textMuted, fontFamily: FONT_FAMILY.mono, fontSize: 12 }}>└─</span>
                            {child.iconUri ? (
                              <Img src={child.iconUri} style={{ width: 15, height: 15, objectFit: "contain", flexShrink: 0 }} />
                            ) : (
                              <AssetIcon kind={child.kind ?? "file"} size={14} color={COLORS.input} />
                            )}
                            <span
                              style={{
                                fontFamily: FONT_FAMILY.mono,
                                fontSize: 15,
                                color: COLORS.textPrimary,
                                whiteSpace: "nowrap",
                                overflow: "hidden",
                                textOverflow: "ellipsis",
                              }}
                            >
                              {child.path}
                            </span>
                          </div>
                          <span style={{ fontSize: 13, color: COLORS.textSecondary, whiteSpace: "nowrap" }}>
                            {child.role}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </StageShell>
  );
};
