import React from "react";
import { codeToTokens } from "shiki";
import {
  continueRender,
  delayRender,
  interpolate,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";

interface CodeWalkthroughProps {
  code: string;
  language: string;
  filePath: string;
  highlightLines: number[];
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
  title,
}) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const lines = React.useMemo(() => (code || "").split("\n").slice(0, 26), [code]);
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

  const revealCount = Math.ceil(
    interpolate(
      frame,
      [0, Math.max(15, durationInFrames * 0.4)],
      [1, Math.max(1, lines.length)],
      { extrapolateRight: "clamp" }
    )
  );

  const displayLines: TokenSpan[][] =
    tokens || lines.map((l) => [{ content: l, color: "#c9d1d9" }]);

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        backgroundColor: "#0d1117",
        padding: "36px 48px",
        fontFamily: "'JetBrains Mono', 'Fira Code', monospace",
        display: "flex",
        flexDirection: "column",
        boxSizing: "border-box",
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: 18,
          paddingBottom: 12,
          borderBottom: "1px solid #30363d",
        }}
      >
        <div style={{ fontSize: 24, fontWeight: 700, color: "#58a6ff" }}>
          {title || filePath}
        </div>
        <div
          style={{
            fontSize: 16,
            color: "#8b949e",
            backgroundColor: "#161b22",
            padding: "6px 14px",
            borderRadius: 6,
            border: "1px solid #30363d",
          }}
        >
          {filePath} ({language})
        </div>
      </div>

      <div
        style={{
          flex: 1,
          backgroundColor: "#161b22",
          borderRadius: 10,
          border: "1px solid #30363d",
          padding: "18px 0",
          overflow: "hidden",
        }}
      >
        {displayLines.map((lineTokens, idx) => {
          const lineNum = idx + 1;
          const isHighlighted = highlightLines.includes(lineNum);
          const visible = lineNum <= revealCount;
          return (
            <div
              key={idx}
              style={{
                display: "flex",
                padding: "2px 20px",
                fontSize: 18,
                lineHeight: 1.45,
                opacity: visible ? (isHighlighted || highlightLines.length === 0 ? 1 : 0.45) : 0.12,
                backgroundColor: isHighlighted ? "rgba(56, 139, 253, 0.18)" : "transparent",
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
  );
};
