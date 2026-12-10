import React, { useEffect, useState } from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";

interface ContributeTerminalProps {
  sceneId: string;
  setupCommands?: string[];
  testCommands?: string[];
}

export const ContributeTerminal: React.FC<ContributeTerminalProps> = ({ sceneId, setupCommands = [], testCommands = [] }) => {
  const frame = useCurrentFrame();
  const videoConfig = useVideoConfig();
  const totalDuration = videoConfig.durationInFrames / videoConfig.fps;
  const [displayedCommands, setDisplayedCommands] = useState<string[]>([]);
  const [currentCommand, setCurrentCommand] = useState(0);

  useEffect(() => {
    const totalSteps = setupCommands.length + testCommands.length;
    const stepDuration = totalDuration / Math.max(totalSteps, 1);
    const step = Math.min(Math.floor(frame / stepDuration), totalSteps - 1);
    const allCommands = [...setupCommands, ...testCommands];
    if (step < allCommands.length) {
      setDisplayedCommands(allCommands.slice(0, step + 1));
      setCurrentCommand(step);
    }
  }, [frame, setupCommands, testCommands, totalDuration]);

  const getCommandStyle = (cmd: string, isCurrent: boolean) => {
    return {
      fontFamily: "monospace",
      fontSize: "12px",
      color: "#f8f9fa",
      backgroundColor: "#212529",
      padding: "8px",
      borderLeft: isCurrent ? "4px solid #007bff" : "4px solid #343a40",
      marginBottom: "4px",
      opacity: isCurrent ? 1 : 0.6,
    };
  };

  const renderPrompt = (isFirst: boolean) => (
    <div
      style={{
        fontFamily: "monospace",
        fontSize: "12px",
        color: "#6c757d",
        marginBottom: "4px",
      }}
    >
      {isFirst ? "$ " : "> "}
    </div>
  );

  return (
    <div
      style={{
        backgroundColor: "#000000",
        border: "1px solid #495057",
        borderRadius: "8px",
        padding: "12px",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        fontFamily: "-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, sans-serif",
      }}
    >
      <div
        style={{
          borderBottom: "1px solid #495057",
          paddingBottom: "8px",
          marginBottom: "12px",
        }}
      >
        <h3
          style={{
            margin: "0 0 4px 0",
            fontSize: "14px",
            fontWeight: "600",
            color: "#e9ecef",
          }}
        >
          {sceneId} — Setup & Test
        </h3>
        <div style={{ fontSize: "11px", color: "#adb5bd" }}>{"Terminal simulation"}</div>
      </div>
      <div style={{ flex: 1, overflow: "auto", position: "relative" }}>
        <div style={{ position: "absolute", top: "0", left: "0", right: "0", bottom: "0", backgroundColor: "#000000" }} />
        {displayedCommands.map((cmd, idx) => (
          <div key={idx} style={{ marginBottom: "4px" }}>
            {renderPrompt(idx === 0)}
            <div style={getCommandStyle(cmd, idx === currentCommand)}>{cmd}</div>
            {idx < displayedCommands.length - 1 && (
              <div
                style={{
                  fontFamily: "monospace",
                  fontSize: "11px",
                  color: "#6c757d",
                  marginLeft: "24px",
                  marginBottom: "4px",
                }}
              >
                # (simulated output)
              </div>
            )}
          </div>
        ))}
        {displayedCommands.length === 0 && (
          <div
            style={{
              color: "#6c757d",
              fontStyle: "italic",
              fontSize: "11px",
              textAlign: "center",
              marginTop: "40px",
            }}
          >
            No commands to display
          </div>
        )}
      </div>
    </div>
  );
};