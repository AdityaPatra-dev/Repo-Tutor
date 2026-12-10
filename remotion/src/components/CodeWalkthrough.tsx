import React from "react";
import { codeToTokens } from "shiki";
import {
  continueRender,
  delayRender,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import type { CodeBeat } from "../Root";

interface CodeWalkthroughProps {
  code: string;
  language: string;
  filePath: string;
  highlightLines: number[];
  beats?: CodeBeat[];
  sceneId: string;
  title?: string;
}

interface TokenSpan {
  content: string;
  color?: string;
}

export const CodeWalkthrough: React.FC<CodeWalkthroughProps> = ({
  code,
  language,
  filePath,
  highlightLines,
  beats = [],
  title,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const currentSec = frame / fps;

  const lines = React.useMemo(() => (code || "").split("\n").slice(0, 60), [code]);
  const snippet = React.useMemo(() => lines.join("\n"), [lines]);

  const [tokens, setTokens] = React.useState<TokenSpan[][] | null>(null);
  const [handle] = React.useState(() => delayRender("shiki-highlight"));

  React.useEffect(() => {
    let cancelled = false;
    codeToTokens(snippet, {
      lang: (language || "python") as any,
      theme: "github-dark",
    })
      .then((res) => {
        if (!cancelled) {
          setTokens(
            res.tokens.map((line) =>
              line.map((t) => ({ content: t.content, color: t.color }))
            )
          );
          continueRender(handle);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setTokens(lines.map((l) => [{ content: l, color: "#c9d1d9" }]));
          continueRender(handle);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [snippet, language, handle, lines]);

  // Determine active beat from audio timestamp
  const activeBeat = React.useMemo(() => {
    if (!beats || beats.length === 0) return null;
    return (
      beats.find((b) => currentSec >= b.startSec && currentSec <= b.endSec) ||
      beats[beats.length - 1]
    );
  }, [beats, currentSec]);

  const activeHighlights = activeBeat?.highlightLines?.length
    ? activeBeat.highlightLines
    : highlightLines;

  // Smooth vertical scroll to keep active highlighted lines centered
  const lineHeightPx = 28;
  const visibleWindowLines = 15;
  const firstFocusLine = activeHighlights.length > 0 ? activeHighlights[0] : 1;
  const targetOffsetLines = Math.max(
    0,
    Math.min(lines.length - visibleWindowLines, firstFocusLine - 4)
  );
  const beatStartFrame = activeBeat ? Math.round(activeBeat.startSec * fps) : 0;
  const beatProgress = spring({
    frame: Math.max(0, frame - beatStartFrame),
    fps,
    config: { damping: 18, stiffness: 90 },
  });
  const scrollY = interpolate(
    beatProgress,
    [0, 1],
    [Math.max(0, targetOffsetLines - 2) * lineHeightPx, targetOffsetLines * lineHeightPx]
  );

  const displayLines: TokenSpan[][] =
    tokens || lines.map((l) => [{ content: l, color: "#c9d1d9" }]);

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        backgroundColor: "#0d1117",
        padding: "28px 44px",
        fontFamily: "'JetBrains Mono', 'Fira Code', monospace",
        display: "flex",
        flexDirection: "column",
        boxSizing: "border-box",
      }}
    >
      {/* Header bar */}
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: 14,
          paddingBottom: 10,
          borderBottom: "1px solid #30363d",
        }}
      >
        <div style={{ fontSize: 22, fontWeight: 700, color: "#58a6ff" }}>
          {title || filePath}
        </div>
        <div
          style={{
            fontSize: 15,
            color: "#8b949e",
            backgroundColor: "#161b22",
            padding: "5px 12px",
            borderRadius: 6,
            border: "1px solid #30363d",
          }}
        >
          {filePath} ({language})
        </div>
      </div>

      {/* Scrolling code viewport */}
      <div
        style={{
          flex: 1,
          backgroundColor: "#161b22",
          borderRadius: 10,
          border: "1px solid #30363d",
          padding: "14px 0",
          overflow: "hidden",
          position: "relative",
        }}
      >
        <div style={{ transform: `translateY(-${scrollY}px)` }}>
          {displayLines.map((lineTokens, idx) => {
            const lineNum = idx + 1;
            const isHighlighted = activeHighlights.includes(lineNum);
            return (
              <div
                key={idx}
                style={{
                  display: "flex",
                  alignItems: "center",
                  height: lineHeightPx,
                  padding: "0 20px",
                  fontSize: 17,
                  opacity: isHighlighted || activeHighlights.length === 0 ? 1 : 0.28,
                  backgroundColor: isHighlighted ? "rgba(56, 139, 253, 0.2)" : "transparent",
                  borderLeft: isHighlighted ? "4px solid #58a6ff" : "4px solid transparent",
                }}
              >
                <span style={{ width: 44, color: "#6e7681", userSelect: "none" }}>
                  {lineNum}
                </span>
                <span style={{ whiteSpace: "pre" }}>
                  {lineTokens.length > 0 ? (
                    lineTokens.map((tok, tIdx) => (
                      <span key={tIdx} style={{ color: tok.color || "#c9d1d9" }}>
                        {tok.content}
                      </span>
                    ))
                  ) : (
                    <span> </span>
                  )}
                </span>
              </div>
            );
          })}
        </div>
      </div>

      {/* Synced ZacharyLLM-style bottom callout */}
      {activeBeat?.caption && (
        <div
          style={{
            marginTop: 14,
            padding: "12px 18px",
            backgroundColor: "#161b22",
            border: "1px solid #388bfd",
            borderLeft: "5px solid #58a6ff",
            borderRadius: 8,
            color: "#e6edf3",
            fontFamily: "system-ui, -apple-system, sans-serif",
            fontSize: 17,
            lineHeight: 1.4,
          }}
        >
          {activeBeat.caption}
        </div>
      )}
    </div>
  );
};
