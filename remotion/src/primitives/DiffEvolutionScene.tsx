import React, { useEffect, useState } from "react";
import { StageShell, ProvenanceTag } from "../design/StageShell";
import {
  COLORS,
  FONT_FAMILY,
  TYPE_SCALE,
  SPRING_PRESETS,
} from "../design/tokens";
import {
  continueRender,
  delayRender,
  spring,
  interpolate,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { codeToTokens, ThemedToken } from "shiki";

export interface DiffEvolutionStep {
  startFrame: number;
  endFrame: number;
  focusSide: "before" | "after" | "split";
  highlightBeforeLines?: number[];
  highlightAfterLines?: number[];
  caption: string;
}

export interface DiffEvolutionProps {
  title: string;
  filePath: string;
  provenance: ProvenanceTag;
  beforeCode: string;
  afterCode: string;
  steps: DiffEvolutionStep[];
}

export const DiffEvolutionScene: React.FC<DiffEvolutionProps> = ({
  title,
  filePath,
  provenance,
  beforeCode,
  afterCode,
  steps,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const [tokensBefore, setTokensBefore] = useState<ThemedToken[][] | null>(null);
  const [tokensAfter, setTokensAfter] = useState<ThemedToken[][] | null>(null);
  const [handleBefore] = useState(() => delayRender("before-tokenize"));
  const [handleAfter] = useState(() => delayRender("after-tokenize"));

  useEffect(() => {
    let cancelled = false;
    codeToTokens(beforeCode, { lang: "tsx", theme: "github-dark-default" })
      .then((tokens) => !cancelled && setTokensBefore(tokens.tokens))
      .finally(() => continueRender(handleBefore));
    codeToTokens(afterCode, { lang: "tsx", theme: "github-dark-default" })
      .then((tokens) => !cancelled && setTokensAfter(tokens.tokens))
      .finally(() => continueRender(handleAfter));
    return () => { cancelled = true };
  }, [beforeCode, afterCode, handleBefore, handleAfter]);

  const activeStep = steps.find(
    (step) => frame >= step.startFrame && frame <= step.endFrame
  );
  const stepAge = activeStep ? Math.max(0, frame - activeStep.startFrame) : 0;

  const camSpring = spring({ frame: stepAge, fps, config: SPRING_PRESETS.camera });
  const focusFactor = activeStep?.focusSide === "split" ? 0 : 0.3;
  const camX = interpolate(
    camSpring,
    [0, 1],
    activeStep?.focusSide === "before" ? [-focusFactor, 0] : [0, focusFactor]
  );

  const codeBlocks = [
    { tokens: tokensBefore, highlights: activeStep?.highlightBeforeLines },
    { tokens: tokensAfter, highlights: activeStep?.highlightAfterLines },
  ];

  return (
    <StageShell
      title={title}
      subtitle={filePath}
      provenance={provenance}
      caption={activeStep?.caption || ""}
    >
      <div
        style={{
          display: "flex",
          gap: 32,
          padding: 32,
          height: "100%",
          transform: `translateX(${camX * 100}%)`,
        }}
      >
        {codeBlocks.map(({ tokens, highlights }, idx) => (
          <div
            key={idx}
            style={{
              flex: 1,
              backgroundColor: COLORS.surfaceCode,
              border: `1px solid ${COLORS.border}`,
              borderRadius: 8,
              padding: 24,
              overflow: "hidden",
            }}
          >
            <div style={{ ...TYPE_SCALE.badge, marginBottom: 16 }}>
              {idx === 0 ? "Before" : "After"}
            </div>
            <div style={{ height: 400, overflow: "hidden" }}>
              {tokens?.map((line, lineIdx) => {
                const isHighlighted = highlights?.includes(lineIdx + 1);
                return (
                  <div
                    key={lineIdx}
                    style={{
                      marginLeft: -24,
                      marginRight: -24,
                      padding: "0 24px",
                      marginBottom: 4,
                      backgroundColor: isHighlighted ? `${COLORS.active}22` : "transparent",
                      borderLeft: isHighlighted ? `3px solid ${COLORS.active}` : "none",
                      opacity: interpolate(
                        stepAge,
                        [0, 30],
                        [0, 1],
                        { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
                      ),
                    }}
                  >
                    {line.map((token, tIdx) => (
                      <span
                        key={tIdx}
                        style={{ color: token.color || COLORS.textPrimary }}
                      >
                        {token.content}
                      </span>
                    ))}
                  </div>
                );
              })}
            </div>
          </div>
        ))}
      </div>
    </StageShell>
  );
};
