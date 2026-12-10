import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

interface FolderTreeProps {
  title: string;
  filePath: string;
}

export const FolderTree: React.FC<FolderTreeProps> = ({ title, filePath }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const parts = (filePath || "src/main.py").split("/").filter(Boolean);

  const titleOpacity = interpolate(frame, [0, 12], [0, 1], { extrapolateRight: "clamp" });

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        background: "radial-gradient(circle at top left, #161b22 0%, #0d1117 75%)",
        padding: "56px 72px",
        fontFamily: "'JetBrains Mono', 'Fira Code', monospace",
        display: "flex",
        flexDirection: "column",
        justifyContent: "center",
        boxSizing: "border-box",
      }}
    >
      <div
        style={{
          fontSize: 34,
          fontWeight: 700,
          color: "#58a6ff",
          marginBottom: 28,
          opacity: titleOpacity,
        }}
      >
        {title}
      </div>

      <div
        style={{
          backgroundColor: "#161b22",
          border: "1px solid #30363d",
          borderRadius: 14,
          padding: "28px 32px",
          boxShadow: "0 16px 36px rgba(0,0,0,0.45)",
        }}
      >
        {parts.map((part, idx) => {
          const isLast = idx === parts.length - 1;
          const enter = spring({
            frame: Math.max(0, frame - idx * 6),
            fps,
            config: { damping: 16, stiffness: 110 },
          });
          const pulse = isLast ? 0.16 + 0.08 * Math.sin(frame / 8) : 0;
          return (
            <div
              key={idx}
              style={{
                marginLeft: idx * 28,
                marginBottom: 12,
                padding: "10px 16px",
                borderRadius: 8,
                fontSize: 22,
                display: "flex",
                alignItems: "center",
                gap: 12,
                opacity: enter,
                transform: `translateX(${interpolate(enter, [0, 1], [-18, 0])}px)`,
                color: isLast ? "#ffffff" : "#8b949e",
                fontWeight: isLast ? 700 : 500,
                backgroundColor: isLast ? `rgba(56, 139, 253, ${pulse.toFixed(3)})` : "transparent",
                borderLeft: isLast ? "4px solid #58a6ff" : "4px solid transparent",
              }}
            >
              <span>{isLast ? "📄" : "📁"}</span>
              <span>{part}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
};
