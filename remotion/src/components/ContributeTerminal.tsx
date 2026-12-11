import React from "react";
import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";

interface ContributeTerminalProps {
  sceneId: string;
  setupCommands?: string[];
  testCommands?: string[];
}

export const ContributeTerminal: React.FC<ContributeTerminalProps> = ({
  setupCommands = [],
  testCommands = [],
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const currentSec = frame / fps;
  const totalSec = Math.max(1, durationInFrames / fps);

  const allCommands = React.useMemo(() => {
    const list = [
      ...setupCommands.map((c) => ({ kind: "Setup", cmd: c })),
      ...testCommands.map((c) => ({ kind: "Verify", cmd: c })),
    ];
    if (list.length === 0) {
      return [
        { kind: "Clone", cmd: "git clone <repository-url> && cd repo" },
        { kind: "Setup", cmd: "pip install -e ." },
        { kind: "Verify", cmd: "pytest" },
      ];
    }
    return list;
  }, [setupCommands, testCommands]);

  const stepDur = totalSec / allCommands.length;
  const activeIdx = Math.min(allCommands.length - 1, Math.floor(currentSec / stepDur));
  const stepProgress = (currentSec - activeIdx * stepDur) / Math.max(0.1, stepDur);
  const typedChars = Math.max(1, Math.floor(interpolate(stepProgress, [0, 0.55], [0, allCommands[activeIdx].cmd.length], { extrapolateRight: "clamp" })));
  const cursorVisible = Math.floor(frame / 12) % 2 === 0;

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        background: "radial-gradient(circle at top right, #161b22 0%, #0d1117 75%)",
        padding: "56px 84px",
        display: "flex",
        flexDirection: "column",
        boxSizing: "border-box",
        fontFamily: "'JetBrains Mono', 'Fira Code', monospace",
      }}
    >
      <div style={{ fontSize: 38, fontWeight: 700, color: "#58a6ff", marginBottom: 24 }}>
        How to Run, Test &amp; Contribute
      </div>

      <div
        style={{
          flex: 1,
          backgroundColor: "#0d1117",
          border: "1px solid #30363d",
          borderRadius: 16,
          boxShadow: "0 24px 50px rgba(0,0,0,0.55)",
          overflow: "hidden",
          display: "flex",
          flexDirection: "column",
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            padding: "14px 22px",
            backgroundColor: "#161b22",
            borderBottom: "1px solid #30363d",
          }}
        >
          <div style={{ display: "flex", gap: 10 }}>
            <span style={{ width: 14, height: 14, borderRadius: "50%", backgroundColor: "#ff5f56" }} />
            <span style={{ width: 14, height: 14, borderRadius: "50%", backgroundColor: "#ffbd2e" }} />
            <span style={{ width: 14, height: 14, borderRadius: "50%", backgroundColor: "#27c93f" }} />
          </div>
          <div style={{ fontSize: 18, color: "#8b949e" }}>bash — contributor quickstart</div>
          <div style={{ fontSize: 16, color: "#3fb950" }}>READY</div>
        </div>

        <div style={{ flex: 1, padding: "32px 36px", display: "flex", flexDirection: "column", gap: 20 }}>
          {allCommands.slice(0, activeIdx + 1).map((item, idx) => {
            const isCurrent = idx === activeIdx;
            const shown = isCurrent ? item.cmd.slice(0, typedChars) : item.cmd;
            return (
              <div
                key={idx}
                style={{
                  backgroundColor: isCurrent ? "rgba(56, 139, 253, 0.12)" : "#161b22",
                  border: isCurrent ? "1px solid #388bfd" : "1px solid #30363d",
                  borderLeft: isCurrent ? "5px solid #58a6ff" : "5px solid #3fb950",
                  borderRadius: 10,
                  padding: "18px 24px",
                }}
              >
                <div style={{ fontSize: 16, color: isCurrent ? "#58a6ff" : "#3fb950", marginBottom: 8, fontWeight: 700 }}>
                  {item.kind}
                </div>
                <div style={{ fontSize: 26, color: "#e6edf3" }}>
                  <span style={{ color: "#3fb950", marginRight: 12 }}>$</span>
                  {shown}
                  {isCurrent && cursorVisible && (
                    <span style={{ display: "inline-block", width: 12, height: 26, backgroundColor: "#58a6ff", marginLeft: 4, verticalAlign: "middle" }} />
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
