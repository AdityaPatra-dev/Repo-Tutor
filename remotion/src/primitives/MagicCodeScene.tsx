import React, { useEffect, useState } from "react";
import {
  continueRender,
  delayRender,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { codeToTokens, ThemedToken } from "shiki";
import { StageShell, ProvenanceTag } from "../design/StageShell";
import { AssetIcon } from "../design/AssetIcon";
import {
  COLORS,
  FONT_FAMILY,
  RADII,
  SHADOWS,
  SPACING,
  SPRING_PRESETS,
  TYPE_SCALE,
} from "../design/tokens";

export interface CodeCallout {
  line: number;
  label: string;
  accent?: string;
}

export interface MagicCodeStep {
  startFrame: number;
  endFrame: number;
  code: string;
  highlightLines: number[];
  caption: string;
  callout?: CodeCallout;
}

export interface MagicCodeProps {
  title: string;
  filePath: string;
  provenance: ProvenanceTag;
  language?: string;
  steps: MagicCodeStep[];
}

const LINE_HEIGHT = 34;

export const MagicCodeScene: React.FC<MagicCodeProps> = ({
  title,
  filePath,
  provenance,
  language = "python",
  steps,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const [tokenizedSteps, setTokenizedSteps] = useState<ThemedToken[][][] | null>(null);
  const [handle] = useState(() => delayRender("shiki-magic-steps"));

  useEffect(() => {
    let cancelled = false;
    Promise.all(
      steps.map((s) =>
        codeToTokens(s.code, {
          lang: language as Parameters<typeof codeToTokens>[1]["lang"],
          theme: "github-dark-default",
        }).then((r) => r.tokens)
      )
    )
      .then((all) => {
        if (!cancelled) {
          setTokenizedSteps(all);
          continueRender(handle);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setTokenizedSteps(
            steps.map((s) =>
              s.code.split("\n").map((l) => [{ content: l, color: COLORS.textPrimary, offset: 0 }])
            )
          );
          continueRender(handle);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [steps, language, handle]);

  const activeIdx = Math.max(
    0,
    steps.findIndex((s) => frame >= s.startFrame && frame <= s.endFrame)
  );
  const step = steps[activeIdx] ?? steps[0];
  const prevIdx = Math.max(0, activeIdx - 1);
  const prevStep = steps[prevIdx];
  const stepAge = Math.max(0, frame - step.startFrame);

  const morphProgress =
    activeIdx === 0
      ? 1
      : spring({
          frame: stepAge,
          fps,
          config: SPRING_PRESETS.smooth,
        });

  const currLines = tokenizedSteps?.[activeIdx] ?? [];
  const prevLines = tokenizedSteps?.[prevIdx] ?? [];
  const prevRawLines = prevStep?.code.split("\n") ?? [];
  const currRawLines = step.code.split("\n");

  const containerHeight = Math.max(currRawLines.length, 8) * LINE_HEIGHT + 44;

  return (
    <StageShell title={title} subtitle={filePath} provenance={provenance} caption={step.caption}>
      <div
        style={{
          height: "100%",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        <div
          style={{
            width: 1380,
            backgroundColor: COLORS.surface,
            border: `1px solid ${COLORS.border}`,
            borderRadius: RADII.lg,
            boxShadow: SHADOWS.elevated,
            overflow: "hidden",
          }}
        >
          {/* Editor Header */}
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              padding: "14px 24px",
              backgroundColor: COLORS.surfaceElevated,
              borderBottom: `1px solid ${COLORS.borderSubtle}`,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <AssetIcon kind="file" size={18} color={COLORS.input} />
              <span style={{ fontFamily: FONT_FAMILY.mono, fontSize: 16, color: COLORS.textPrimary }}>
                {filePath}
              </span>
            </div>
            <span style={{ ...TYPE_SCALE.badge, fontFamily: FONT_FAMILY.mono, color: COLORS.textSecondary }}>
              STEP {activeIdx + 1} / {steps.length}
            </span>
          </div>

          {/* Morphing Code Canvas */}
          <div
            style={{
              position: "relative",
              height: containerHeight,
              padding: "22px 28px",
              backgroundColor: COLORS.surfaceCode,
              fontFamily: FONT_FAMILY.mono,
              ...TYPE_SCALE.code,
              boxSizing: "border-box",
            }}
          >
            {currLines.map((lineTokens, idx) => {
              const lineNo = idx + 1;
              const rawText = currRawLines[idx] ?? "";
              const prevMatchIdx =
                activeIdx === 0 ? idx : prevRawLines.findIndex((l) => l === rawText);
              const isNewLine = activeIdx > 0 && prevMatchIdx === -1;
              const startY = (prevMatchIdx >= 0 ? prevMatchIdx : idx) * LINE_HEIGHT;
              const targetY = idx * LINE_HEIGHT;
              const y = interpolate(morphProgress, [0, 1], [startY, targetY]);

              const isHighlighted = step.highlightLines.includes(lineNo);
              const baseOpacity = isHighlighted ? 1 : 0.36;
              const lineOpacity = isNewLine
                ? interpolate(morphProgress, [0.15, 1], [0, baseOpacity], {
                    extrapolateLeft: "clamp",
                    extrapolateRight: "clamp",
                  })
                : baseOpacity;

              const slideX = isNewLine ? interpolate(morphProgress, [0, 1], [24, 0]) : 0;

              return (
                <div
                  key={`${activeIdx}-${idx}`}
                  style={{
                    position: "absolute",
                    left: 28,
                    right: 28,
                    top: 22 + y,
                    height: LINE_HEIGHT,
                    display: "flex",
                    alignItems: "center",
                    padding: "0 14px",
                    borderRadius: 6,
                    backgroundColor: isHighlighted
                      ? isNewLine
                        ? `${COLORS.success}20`
                        : `${COLORS.active}22`
                      : "transparent",
                    borderLeft: isHighlighted
                      ? `3px solid ${isNewLine ? COLORS.success : COLORS.active}`
                      : "3px solid transparent",
                    opacity: lineOpacity,
                    transform: `translateX(${slideX}px)`,
                    whiteSpace: "pre",
                  }}
                >
                  <span
                    style={{
                      width: 42,
                      flexShrink: 0,
                      fontSize: 16,
                      color: isHighlighted ? COLORS.input : COLORS.textMuted,
                    }}
                  >
                    {String(lineNo).padStart(2, "0")}
                  </span>
                  <span>
                    {lineTokens.map((tok, tIdx) => (
                      <span key={tIdx} style={{ color: tok.color || COLORS.textPrimary }}>
                        {tok.content}
                      </span>
                    ))}
                  </span>
                </div>
              );
            })}

            {/* Optional Callout Pill */}
            {step.callout && (
              <div
                style={{
                  position: "absolute",
                  right: 36,
                  top: 22 + (step.callout.line - 1) * LINE_HEIGHT - 2,
                  backgroundColor: COLORS.surfaceElevated,
                  border: `1.5px solid ${step.callout.accent ?? COLORS.warning}`,
                  borderRadius: RADII.pill,
                  padding: "6px 16px",
                  fontSize: 14,
                  fontFamily: FONT_FAMILY.sans,
                  fontWeight: 600,
                  color: step.callout.accent ?? COLORS.warning,
                  boxShadow: SHADOWS.card,
                  opacity: interpolate(morphProgress, [0.3, 1], [0, 1], {
                    extrapolateLeft: "clamp",
                    extrapolateRight: "clamp",
                  }),
                }}
              >
                {step.callout.label}
              </div>
            )}

            {/* Exiting lines from previous step */}
            {activeIdx > 0 &&
              morphProgress < 0.85 &&
              prevLines.map((lineTokens, pIdx) => {
                const raw = prevRawLines[pIdx] ?? "";
                if (currRawLines.includes(raw)) return null;
                return (
                  <div
                    key={`exit-${activeIdx}-${pIdx}`}
                    style={{
                      position: "absolute",
                      left: 42,
                      top: 22 + pIdx * LINE_HEIGHT,
                      height: LINE_HEIGHT,
                      display: "flex",
                      alignItems: "center",
                      opacity: interpolate(morphProgress, [0, 0.7], [0.5, 0], {
                        extrapolateRight: "clamp",
                      }),
                      transform: `translateX(${interpolate(morphProgress, [0, 0.7], [0, -24])}px)`,
                      whiteSpace: "pre",
                    }}
                  >
                    {lineTokens.map((tok, tIdx) => (
                      <span key={tIdx} style={{ color: tok.color || COLORS.textMuted }}>
                        {tok.content}
                      </span>
                    ))}
                  </div>
                );
              })}
          </div>
        </div>
      </div>
    </StageShell>
  );
};
