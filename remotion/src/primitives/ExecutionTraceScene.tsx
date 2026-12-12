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

export interface StateEntry {
  key: string;
  value: string;
  status?: "unchanged" | "read" | "added" | "updated";
}

export interface TimelineSubEvent {
  startFrame: number;
  endFrame: number;
  highlightLines?: number[];
  pulseKey?: string;
}

export interface ExecutionStep {
  startFrame: number;
  endFrame: number;
  highlightLines: number[];
  caption: string;
  focusTarget?: "overview" | "code" | "state";
  edgeLabel?: string;
  inputLabel?: string;
  outputLabel?: string;
  inputEntries: StateEntry[];
  outputEntries: StateEntry[];
  subEvents?: TimelineSubEvent[];
}

export interface ExecutionTraceProps {
  title: string;
  filePath: string;
  provenance: ProvenanceTag;
  code: string;
  language?: string;
  steps: ExecutionStep[];
}

const STATUS_COLOR: Record<NonNullable<StateEntry["status"]>, string> = {
  unchanged: COLORS.textSecondary,
  read: COLORS.input,
  added: COLORS.success,
  updated: COLORS.warning,
};

export const ExecutionTraceScene: React.FC<ExecutionTraceProps> = ({
  title,
  filePath,
  provenance,
  code,
  language = "python",
  steps,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const [tokens, setTokens] = useState<ThemedToken[][] | null>(null);
  const [handle] = useState(() => delayRender("shiki-tokenize"));

  useEffect(() => {
    let cancelled = false;
    codeToTokens(code, {
      lang: language as Parameters<typeof codeToTokens>[1]["lang"],
      theme: "github-dark-default",
    })
      .then((res) => {
        if (!cancelled) {
          setTokens(res.tokens);
          continueRender(handle);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setTokens(
            code.split("\n").map((line) => [{ content: line, color: COLORS.textPrimary, offset: 0 }])
          );
          continueRender(handle);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [code, language, handle]);

  const activeIdx = Math.max(
    0,
    steps.findIndex((s) => frame >= s.startFrame && frame <= s.endFrame)
  );
  const step = steps[activeIdx] ?? steps[0];
  const activeSub = step.subEvents?.find((e) => frame >= e.startFrame && frame <= e.endFrame);
  const activeHighlightLines =
    activeSub?.highlightLines && activeSub.highlightLines.length > 0
      ? activeSub.highlightLines
      : step.highlightLines;
  const stepAge = Math.max(0, frame - step.startFrame);

  // Purposeful camera framing: hold still on overview, gently emphasize code or state without clipping
  const targetScale =
    step.focusTarget === "overview" ? 1.0 : 1.035;
  const transformOrigin =
    step.focusTarget === "code"
      ? "left center"
      : step.focusTarget === "state"
      ? "right center"
      : "center center";

  const camSpring = spring({
    frame: stepAge,
    fps,
    config: SPRING_PRESETS.camera,
  });

  const prevStep = steps[Math.max(0, activeIdx - 1)];
  const prevScale =
    !prevStep || prevStep.focusTarget === "overview" ? 1.0 : 1.035;

  const scale = activeIdx === 0 ? targetScale : interpolate(camSpring, [0, 1], [prevScale, targetScale]);
  const codeDimmed = step.focusTarget === "state" ? 0.55 : 1;
  const stateDimmed = step.focusTarget === "code" ? 0.55 : 1;

  const cardEnter = spring({
    frame: stepAge,
    fps,
    config: SPRING_PRESETS.smooth,
  });

  const packetProgress = interpolate(stepAge, [8, 42], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const lines = tokens ?? code.split("\n").map((l) => [{ content: l, color: COLORS.textPrimary, offset: 0 }]);

  // Smooth vertical scrolling for longer files (> 18 lines) so active highlightLines stay centered
  const LINE_HEIGHT_PX = 34;
  const VISIBLE_LINES = 18;
  const maxScrollLines = Math.max(0, lines.length - VISIBLE_LINES);
  const avgLine = (hl: number[]) =>
    hl.length > 0 ? hl.reduce((a, b) => a + b, 0) / hl.length : 1;
  const toScrollOffset = (centerLine: number) =>
    Math.min(maxScrollLines, Math.max(0, centerLine - VISIBLE_LINES * 0.45)) * LINE_HEIGHT_PX;
  const targetScrollY = toScrollOffset(avgLine(activeHighlightLines));
  const prevScrollY = toScrollOffset(avgLine(prevStep ? prevStep.highlightLines : step.highlightLines));
  const scrollY =
    maxScrollLines === 0
      ? 0
      : activeIdx === 0
      ? targetScrollY
      : interpolate(camSpring, [0, 1], [prevScrollY, targetScrollY]);

  return (
    <StageShell
      title={title}
      subtitle={filePath}
      provenance={provenance}
      caption={step.caption}
    >
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "1.18fr 0.82fr",
          gap: SPACING.lg,
          height: "100%",
          padding: "8px 10px",
          boxSizing: "border-box",
          transform: `scale(${scale})`,
          transformOrigin,
        }}
      >
        {/* Left: Shiki Code Card */}
        <div
          style={{
            backgroundColor: COLORS.surface,
            border: `1px solid ${COLORS.border}`,
            borderRadius: RADII.lg,
            boxShadow: SHADOWS.card,
            display: "flex",
            flexDirection: "column",
            overflow: "hidden",
            opacity: codeDimmed,
          }}
        >
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              padding: "14px 20px",
              borderBottom: `1px solid ${COLORS.borderSubtle}`,
              backgroundColor: COLORS.surfaceElevated,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <AssetIcon kind="file" size={18} color={COLORS.input} />
              <span style={{ fontFamily: FONT_FAMILY.mono, fontSize: 16, color: COLORS.textPrimary }}>
                {filePath}
              </span>
            </div>
            <span
              style={{
                ...TYPE_SCALE.badge,
                fontFamily: FONT_FAMILY.mono,
                color: COLORS.textSecondary,
              }}
            >
              STEP {activeIdx + 1} / {steps.length}
            </span>
          </div>

          <div
            style={{
              flex: 1,
              padding: "20px 22px",
              backgroundColor: COLORS.surfaceCode,
              fontFamily: FONT_FAMILY.mono,
              ...TYPE_SCALE.code,
              overflow: "hidden",
            }}
          >
            <div style={{ transform: `translateY(-${scrollY}px)` }}>
            {lines.map((lineTokens, idx) => {
              const lineNo = idx + 1;
              const isHighlighted = activeHighlightLines.includes(lineNo);
              return (
                <div
                  key={lineNo}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    padding: "2px 12px",
                    marginLeft: -12,
                    marginRight: -12,
                    borderRadius: 6,
                    backgroundColor: isHighlighted ? `${COLORS.active}22` : "transparent",
                    borderLeft: isHighlighted
                      ? `3px solid ${COLORS.active}`
                      : "3px solid transparent",
                    opacity: isHighlighted ? 1 : 0.36,
                    whiteSpace: "pre",
                  }}
                >
                  <span
                    style={{
                      width: 38,
                      flexShrink: 0,
                      color: isHighlighted ? COLORS.input : COLORS.textMuted,
                      userSelect: "none",
                      fontSize: 16,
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
            </div>
          </div>
        </div>

        {/* Right: Input -> Transform -> Output State */}
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            justifyContent: "center",
            gap: SPACING.sm,
            opacity: stateDimmed,
          }}
        >
          {/* Input State Card */}
          <StateCard
            label={step.inputLabel || "INPUT"}
            accent={COLORS.input}
            iconKind="module"
            entries={step.inputEntries}
          />

          {/* SVG Flow Connector */}
          <div style={{ display: "flex", alignItems: "center", justifyContent: "center", height: 76 }}>
            <svg width={440} height={76} viewBox="0 0 440 76" style={{ overflow: "visible" }}>
              <line
                x1={220}
                y1={2}
                x2={220}
                y2={66}
                stroke={COLORS.borderActive}
                strokeWidth={2.5}
                strokeOpacity={0.6}
              />
              <polygon points="214,60 226,60 220,72" fill={COLORS.dataPacket} />
              <circle
                cx={220}
                cy={interpolate(packetProgress, [0, 1], [6, 58])}
                r={5.5}
                fill={COLORS.dataPacket}
              />
              {step.edgeLabel && (
                <g transform="translate(238, 25)">
                  <rect
                    x={0}
                    y={0}
                    width={196}
                    height={26}
                    rx={6}
                    fill={COLORS.surfaceElevated}
                    stroke={COLORS.border}
                  />
                  <text
                    x={12}
                    y={17}
                    fill={COLORS.textSecondary}
                    fontSize={13}
                    fontFamily={FONT_FAMILY.mono}
                  >
                    {step.edgeLabel}
                  </text>
                </g>
              )}
            </svg>
          </div>

          {/* Output State Card */}
          <div
            style={{
              opacity: interpolate(cardEnter, [0, 1], [0.65, 1]),
              transform: `translateY(${interpolate(cardEnter, [0, 1], [8, 0])}px)`,
            }}
          >
            <StateCard
              label={step.outputLabel || "RETURN / EFFECT"}
              accent={COLORS.success}
              iconKind="transform"
              entries={step.outputEntries}
            />
          </div>
        </div>
      </div>
    </StageShell>
  );
};

const StateCard: React.FC<{
  label: string;
  accent: string;
  iconKind: "module" | "transform";
  entries: StateEntry[];
}> = ({ label, accent, iconKind, entries }) => {
  return (
    <div
      style={{
        backgroundColor: COLORS.surface,
        border: `1px solid ${COLORS.border}`,
        borderRadius: RADII.lg,
        padding: "18px 22px",
        boxShadow: SHADOWS.card,
        display: "flex",
        flexDirection: "column",
        gap: 12,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
        <AssetIcon kind={iconKind} size={18} color={accent} />
        <span
          style={{
            ...TYPE_SCALE.badge,
            fontFamily: FONT_FAMILY.mono,
            color: accent,
          }}
        >
          {label}
        </span>
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        {entries.map((entry) => {
          const c = STATUS_COLOR[entry.status ?? "unchanged"];
          return (
            <div
              key={entry.key}
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: 12,
                backgroundColor: COLORS.surfaceElevated,
                border: `1px solid ${entry.status && entry.status !== "unchanged" ? `${c}55` : COLORS.borderSubtle}`,
                borderRadius: RADII.sm,
                padding: "9px 14px",
                fontFamily: FONT_FAMILY.mono,
                fontSize: 16,
              }}
            >
              <span style={{ color: COLORS.textSecondary }}>{entry.key}</span>
              <span style={{ color: c, fontWeight: 500 }}>{entry.value}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
};
