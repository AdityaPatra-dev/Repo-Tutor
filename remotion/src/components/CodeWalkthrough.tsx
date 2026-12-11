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
  const beatLines = activeBeat?.highlightLines?.length
    ? activeBeat.highlightLines
    : highlightLines;

  // Sweep ONE single active line across `beatLines` as the narrator speaks
  const beatDur = activeBeat ? Math.max(0.5, activeBeat.endSec - activeBeat.startSec) : 5;
  const beatElapsed = activeBeat ? Math.max(0, currentSec - activeBeat.startSec) : 0;
  const beatFraction = Math.min(0.999, beatElapsed / beatDur);
  const activeSingleLine =
    beatLines.length > 0
      ? beatLines[Math.floor(beatFraction * beatLines.length)]
      : 1;

  // Words mentioned in current beat caption for word-level token glow
  const spokenWords = React.useMemo(() => {
    if (!activeBeat?.caption) return new Set<string>();
    return new Set(
      activeBeat.caption
        .toLowerCase()
        .replace(/[^a-z0-9_]/g, " ")
        .split(/\s+/)
        .filter((w) => w.length >= 3)
    );
  }, [activeBeat]);

  // Progressive word-by-word highlight in bottom callout
  const captionWords = React.useMemo(
    () => (activeBeat?.caption ? activeBeat.caption.split(/\s+/) : []),
    [activeBeat]
  );
  const activeWordIdx = Math.min(
    captionWords.length - 1,
    Math.floor(beatFraction * Math.max(1, captionWords.length))
  );

  // Smooth vertical scroll + subtle camera zoom
  const lineHeightPx = 38;
  const visibleWindowLines = 15;
  const targetOffsetLines = Math.max(
    0,
    Math.min(lines.length - visibleWindowLines, activeSingleLine - 5)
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
    [Math.max(0, targetOffsetLines - 1) * lineHeightPx, targetOffsetLines * lineHeightPx]
  );
  const zoomScale =
    interpolate(beatSpring, [0, 0.5, 1], [1.0, 1.015, 1.008]) +
    Math.sin(frame / 22) * 0.003;
  const glowAlpha = 0.22 + 0.08 * Math.sin(frame / 9);
  const progressPct = Math.min(100, (frame / Math.max(1, durationInFrames)) * 100);

  const displayLines: TokenSpan[][] =
    tokens || lines.map((l) => [{ content: l, color: "#c9d1d9" }]);

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        background: "radial-gradient(circle at top right, #161b22 0%, #0d1117 70%)",
        padding: "36px 58px",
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
          marginBottom: 18,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
          {iconUri && (
            <img src={iconUri} style={{ width: 38, height: 38, objectFit: "contain" }} />
          )}
          <div style={{ fontSize: 30, fontWeight: 700, color: "#58a6ff" }}>
            {title || filePath}
          </div>
        </div>
        {beats.length > 0 && (
          <div
            style={{
              fontSize: 18,
              color: "#8b949e",
              backgroundColor: "#161b22",
              padding: "6px 16px",
              borderRadius: 999,
              border: "1px solid #30363d",
            }}
          >
            Line {activeSingleLine} • Step {activeBeatIdx + 1} / {beats.length}
          </div>
        )}
      </div>

      {/* macOS-style Editor Window */}
      <div
        style={{
          flex: 1,
          backgroundColor: "#0d1117",
          borderRadius: 16,
          border: "1px solid #30363d",
          boxShadow: "0 24px 54px rgba(0,0,0,0.55)",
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
            padding: "12px 22px",
            backgroundColor: "#161b22",
            borderBottom: "1px solid #30363d",
          }}
        >
          <div style={{ display: "flex", gap: 10 }}>
            <span style={{ width: 14, height: 14, borderRadius: "50%", backgroundColor: "#ff5f56" }} />
            <span style={{ width: 14, height: 14, borderRadius: "50%", backgroundColor: "#ffbd2e" }} />
            <span style={{ width: 14, height: 14, borderRadius: "50%", backgroundColor: "#27c93f" }} />
          </div>
          <div style={{ fontSize: 18, color: "#8b949e" }}>{filePath}</div>
          <div style={{ fontSize: 16, color: "#58a6ff", textTransform: "uppercase" }}>
            {language}
          </div>
        </div>

        {/* Scrolling code viewport */}
        <div style={{ flex: 1, padding: "16px 0", overflow: "hidden" }}>
          <div style={{ transform: `translateY(-${scrollY}px)` }}>
            {displayLines.map((lineTokens, idx) => {
              const lineNum = idx + 1;
              const isFocusLine = lineNum === activeSingleLine;
              const isContextLine = beatLines.includes(lineNum);
              return (
                <div
                  key={idx}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    height: lineHeightPx,
                    padding: "0 28px",
                    fontSize: 23,
                    opacity: isFocusLine ? 1 : isContextLine ? 0.65 : 0.22,
                    backgroundColor: isFocusLine
                      ? `rgba(56, 139, 253, ${glowAlpha.toFixed(3)})`
                      : "transparent",
                    borderLeft: isFocusLine
                      ? "6px solid #58a6ff"
                      : "6px solid transparent",
                  }}
                >
                  <span style={{ width: 58, color: isFocusLine ? "#58a6ff" : "#6e7681", userSelect: "none" }}>
                    {lineNum}
                  </span>
                  <span style={{ whiteSpace: "pre" }}>
                    {lineTokens.length > 0 ? (
                      lineTokens.map((tok, tIdx) => {
                        const cleanTok = tok.content.trim().toLowerCase();
                        const isKeywordMatch = isFocusLine && cleanTok.length >= 3 && spokenWords.has(cleanTok);
                        return (
                          <span
                            key={tIdx}
                            style={{
                              color: tok.color || "#c9d1d9",
                              backgroundColor: isKeywordMatch ? "rgba(255, 212, 59, 0.22)" : "transparent",
                              borderRadius: isKeywordMatch ? 4 : 0,
                              padding: isKeywordMatch ? "0 3px" : 0,
                            }}
                          >
                            {tok.content}
                          </span>
                        );
                      })
                    ) : (
                      <span> </span>
                    )}
                  </span>
                </div>
              );
            })}
          </div>
        </div>

        <div style={{ height: 4, backgroundColor: "#21262d" }}>
          <div style={{ height: "100%", width: `${progressPct}%`, backgroundColor: "#58a6ff" }} />
        </div>
      </div>

      {/* Synced word-by-word bottom callout */}
      {captionWords.length > 0 && (
        <div
          style={{
            marginTop: 18,
            padding: "16px 26px",
            backgroundColor: "#161b22",
            border: "1px solid #388bfd",
            borderLeft: "6px solid #58a6ff",
            borderRadius: 12,
            fontFamily: "system-ui, -apple-system, sans-serif",
            fontSize: 22,
            lineHeight: 1.45,
            display: "flex",
            flexWrap: "wrap",
            gap: "2px 7px",
          }}
        >
          {captionWords.map((w, wIdx) => (
            <span
              key={wIdx}
              style={{
                color: wIdx === activeWordIdx ? "#ffd43b" : wIdx < activeWordIdx ? "#ffffff" : "#8b949e",
                fontWeight: wIdx === activeWordIdx ? 700 : 400,
              }}
            >
              {w}
            </span>
          ))}
        </div>
      )}
    </div>
  );
};
