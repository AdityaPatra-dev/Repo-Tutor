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
  iconUri?: string;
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
  iconUri,
  highlightLines,
  beats = [],
  title,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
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

  const activeBeatIdx = React.useMemo(() => {
    if (!beats || beats.length === 0) return -1;
    const idx = beats.findIndex((b) => currentSec >= b.startSec && currentSec <= b.endSec);
    return idx >= 0 ? idx : beats.length - 1;
  }, [beats, currentSec]);

  const activeBeat = activeBeatIdx >= 0 ? beats[activeBeatIdx] : null;
  const activeHighlights = activeBeat?.highlightLines?.length
    ? activeBeat.highlightLines
    : highlightLines;

  // Smooth vertical scroll + subtle camera zoom pulse on beat change
  const lineHeightPx = 28;
  const visibleWindowLines = 14;
  const firstFocusLine = activeHighlights.length > 0 ? activeHighlights[0] : 1;
  const targetOffsetLines = Math.max(
    0,
    Math.min(lines.length - visibleWindowLines, firstFocusLine - 4)
  );
  const beatStartFrame = activeBeat ? Math.round(activeBeat.startSec * fps) : 0;
  const beatSpring = spring({
    frame: Math.max(0, frame - beatStartFrame),
    fps,
    config: { damping: 18, stiffness: 85 },
  });
  const scrollY = interpolate(
    beatSpring,
    [0, 1],
    [Math.max(0, targetOffsetLines - 2) * lineHeightPx, targetOffsetLines * lineHeightPx]
  );
  const zoomScale =
    interpolate(beatSpring, [0, 0.5, 1], [1.0, 1.018, 1.01]) +
    Math.sin(frame / 22) * 0.004;
  const glowAlpha = 0.16 + 0.08 * Math.sin(frame / 10);
  const progressPct = Math.min(100, (frame / Math.max(1, durationInFrames)) * 100);

  const displayLines: TokenSpan[][] =
    tokens || lines.map((l) => [{ content: l, color: "#c9d1d9" }]);

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        background: "radial-gradient(circle at top right, #161b22 0%, #0d1117 70%)",
        padding: "24px 40px",
        fontFamily: "'JetBrains Mono', 'Fira Code', monospace",
        display: "flex",
        flexDirection: "column",
        boxSizing: "border-box",
      }}
    >
      {/* Top title & tech badge */}
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: 12,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          {iconUri && (
            <img src={iconUri} style={{ width: 28, height: 28, objectFit: "contain" }} />
          )}
          <div style={{ fontSize: 22, fontWeight: 700, color: "#58a6ff" }}>
            {title || filePath}
          </div>
        </div>
        {beats.length > 0 && (
          <div
            style={{
              fontSize: 13,
              color: "#8b949e",
              backgroundColor: "#161b22",
              padding: "4px 12px",
              borderRadius: 999,
              border: "1px solid #30363d",
            }}
          >
            Step {activeBeatIdx + 1} / {beats.length}
          </div>
        )}
      </div>

      {/* macOS-style Editor Window with camera zoom */}
      <div
        style={{
          flex: 1,
          backgroundColor: "#0d1117",
          borderRadius: 12,
          border: "1px solid #30363d",
          boxShadow: "0 18px 40px rgba(0,0,0,0.5)",
          overflow: "hidden",
          display: "flex",
          flexDirection: "column",
          transform: `scale(${zoomScale})`,
          transformOrigin: "center center",
        }}
      >
        {/* Window Chrome */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            padding: "8px 16px",
            backgroundColor: "#161b22",
            borderBottom: "1px solid #30363d",
          }}
        >
          <div style={{ display: "flex", gap: 8 }}>
            <span style={{ width: 11, height: 11, borderRadius: "50%", backgroundColor: "#ff5f56" }} />
            <span style={{ width: 11, height: 11, borderRadius: "50%", backgroundColor: "#ffbd2e" }} />
            <span style={{ width: 11, height: 11, borderRadius: "50%", backgroundColor: "#27c93f" }} />
          </div>
          <div style={{ fontSize: 14, color: "#8b949e" }}>{filePath}</div>
          <div style={{ fontSize: 12, color: "#58a6ff", textTransform: "uppercase" }}>
            {language}
          </div>
        </div>

        {/* Scrolling code viewport */}
        <div style={{ flex: 1, padding: "12px 0", overflow: "hidden" }}>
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
                    opacity: isHighlighted || activeHighlights.length === 0 ? 1 : 0.25,
                    backgroundColor: isHighlighted ? `rgba(56, 139, 253, ${glowAlpha.toFixed(3)})` : "transparent",
                    borderLeft: isHighlighted ? "4px solid #58a6ff" : "4px solid transparent",
                  }}
                >
                  <span style={{ width: 42, color: "#6e7681", userSelect: "none" }}>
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

        {/* Thin progress bar */}
        <div style={{ height: 3, backgroundColor: "#21262d" }}>
          <div style={{ height: "100%", width: `${progressPct}%`, backgroundColor: "#58a6ff" }} />
        </div>
      </div>

      {/* Synced bottom callout */}
      {activeBeat?.caption && (
        <div
          style={{
            marginTop: 12,
            padding: "11px 18px",
            backgroundColor: "#161b22",
            border: "1px solid #388bfd",
            borderLeft: "5px solid #58a6ff",
            borderRadius: 8,
            color: "#e6edf3",
            fontFamily: "system-ui, -apple-system, sans-serif",
            fontSize: 16,
            lineHeight: 1.38,
          }}
        >
          {activeBeat.caption}
        </div>
      )}
    </div>
  );
};
