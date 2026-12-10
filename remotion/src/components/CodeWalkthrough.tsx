import React from "react";
import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";

interface CodeWalkthroughProps {
  code: string;
  language: string;
  filePath: string;
  highlightLines: number[];
  sceneId: string;
  title?: string;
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
  const lines = (code || "").split("\n").slice(0, 26);

  const revealCount = Math.ceil(
    interpolate(frame, [0, Math.max(15, durationInFrames * 0.4)], [1, Math.max(1, lines.length)], {
      extrapolateRight: "clamp",
    })
  );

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
        {lines.map((line, idx) => {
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
                opacity: visible ? 1 : 0.18,
                backgroundColor: isHighlighted ? "rgba(56, 139, 253, 0.18)" : "transparent",
                borderLeft: isHighlighted ? "4px solid #58a6ff" : "4px solid transparent",
              }}
            >
              <span style={{ width: 44, color: "#6e7681", userSelect: "none" }}>
                {lineNum}
              </span>
              <span style={{ color: isHighlighted ? "#ffffff" : "#c9d1d9", whiteSpace: "pre" }}>
                {line}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
};
