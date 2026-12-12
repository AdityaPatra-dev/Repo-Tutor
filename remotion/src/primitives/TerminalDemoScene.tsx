import React from "react";
import { StageShell, ProvenanceTag } from "../design/StageShell";
import {
  COLORS,
  FONT_FAMILY,
  TYPE_SCALE,
  SPRING_PRESETS,
} from "../design/tokens";
import { spring, interpolate, useCurrentFrame, useVideoConfig } from "remotion";

export interface TerminalDemoStep {
  startFrame: number;
  endFrame: number;
  command: string;
  outputLines: string[];
  caption: string;
  status?: "ok" | "running" | "error";
}

export interface TerminalDemoProps {
  title: string;
  subtitle?: string;
  provenance: ProvenanceTag;
  shellLabel?: string;
  steps: TerminalDemoStep[];
}

export const TerminalDemoScene: React.FC<TerminalDemoProps> = ({
  title,
  subtitle,
  provenance,
  shellLabel = "$",
  steps,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const activeStep = steps.find(
    (step) => frame >= step.startFrame && frame <= step.endFrame
  );
  const stepIndex = activeStep ? steps.indexOf(activeStep) : 0;
  const stepAge = activeStep ? Math.max(0, frame - activeStep.startFrame) : 0;

  // Command typing animation
  const commandProgress = interpolate(
    stepAge,
    [0, 30],
    [0, 1],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );
  const outputProgress = interpolate(
    stepAge,
    [30, 60],
    [0, 1],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  // Status color
  const statusColor = activeStep?.status === "error"
    ? COLORS.error
    : activeStep?.status === "running"
      ? COLORS.warning
      : COLORS.success;

  return (
    <StageShell
      title={title}
      subtitle={subtitle}
      provenance={provenance}
      caption={activeStep?.caption || ""}
    >
      <div
        style={{
          backgroundColor: COLORS.surfaceCode,
          border: `1px solid ${COLORS.border}`,
          borderRadius: 8,
          padding: 24,
          height: "100%",
          display: "flex",
          flexDirection: "column",
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 12,
            marginBottom: 16,
          }}
        >
          <div
            style={{
              ...TYPE_SCALE.badge,
              fontFamily: FONT_FAMILY.mono,
              color: COLORS.textSecondary,
            }}
          >
            {shellLabel}
          </div>
          <div
            style={{
              flex: 1,
              minHeight: 24,
              padding: "4px 8px",
              backgroundColor: COLORS.surfaceElevated,
              border: `1px solid ${COLORS.borderActive}`,
              borderRadius: 6,
              position: "relative",
              overflow: "hidden",
            }}
          >
            <div
              style={{
                position: "absolute",
                inset: 0,
                display: "flex",
                flexDirection: "column",
                opacity: commandProgress,
              }}
            >
              <div
                style={{
                  ...TYPE_SCALE.code,
                  fontFamily: FONT_FAMILY.mono,
                  color: COLORS.textPrimary,
                  whiteSpace: "pre",
                }}
              >
                {activeStep?.command.substring(0, Math.floor(commandProgress * activeStep.command.length))}
                <span style={{ opacity: spring({ frame: stepAge, fps, config: SPRING_PRESETS.smooth }) ? 1 : 0 }}>_</span>
              </div>
            </div>
          </div>
        </div>
        <div
          style={{
            flex: 1,
            minHeight: 0,
            padding: "12px 16px",
            backgroundColor: COLORS.surfaceElevated,
            border: `1px solid ${COLORS.border}`,
            borderRadius: 6,
            position: "relative",
            overflow: "hidden",
          }}
        >
          <div
            style={{
              position: "absolute",
              inset: 0,
              display: "flex",
              flexDirection: "column",
              opacity: outputProgress,
              gap: 8,
            }}
          >
            {activeStep?.outputLines.map((line, idx) => (
              <div
                key={idx}
                style={{
                  ...TYPE_SCALE.code,
                  fontFamily: FONT_FAMILY.mono,
                  color: idx === activeStep.outputLines.length - 1 ? statusColor : COLORS.textSecondary,
                  opacity: interpolate(
                    stepAge - 30 * (idx + 1),
                    [0, 30],
                    [0, 1],
                    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
                  ),
                }}
              >
                {line}
              </div>
            ))}
          </div>
        </div>
      </div>
    </StageShell>
  );
};