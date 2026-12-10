import React from "react";
import { AbsoluteFill, Loop, useCurrentFrame, useVideoConfig } from "remotion";
import type { CodeBeat } from "../Root";
import { AgentRun } from "../remocn/agent-run";
import { BranchTree } from "../remocn/branch-tree";
import { CodeMorph } from "../remocn/code-morph";
import { DeployPipeline } from "../remocn/deploy-pipeline";
import { FlowBuilder } from "../remocn/flow-builder";
import { GraphRelayout } from "../remocn/graph-relayout";
import { NeuralPulse } from "../remocn/neural-pulse";
import { SankeyFlow } from "../remocn/sankey-flow";

interface RemocnRouterProps {
  preset: string;
  title?: string;
  code?: string;
  filePath?: string;
  beats?: CodeBeat[];
}

export const RemocnSceneRouter: React.FC<RemocnRouterProps> = ({
  preset,
  title,
  code,
  filePath,
  beats = [],
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const currentSec = frame / fps;

  const activeBeat = React.useMemo(() => {
    if (!beats || beats.length === 0) return null;
    return (
      beats.find((b) => currentSec >= b.startSec && currentSec <= b.endSec) ||
      beats[beats.length - 1]
    );
  }, [beats, currentSec]);

  const renderPreset = () => {
    switch (preset) {
      case "neural-pulse":
        return (
          <Loop durationInFrames={240}>
            <NeuralPulse
              input={title || "Repository Context"}
              output={filePath || "Knowledge Graph"}
              theme="dark"
            />
          </Loop>
        );
      case "deploy-pipeline":
        return (
          <Loop durationInFrames={240}>
            <DeployPipeline
              project={title || "RepoTutor"}
              branch="main"
              theme="dark"
            />
          </Loop>
        );
      case "branch-tree":
        return (
          <Loop durationInFrames={240}>
            <BranchTree
              title={title || "Repository Structure"}
              rootLabel={filePath || "main"}
              theme="dark"
            />
          </Loop>
        );
      case "sankey-flow":
        return (
          <Loop durationInFrames={240}>
            <SankeyFlow theme="dark" />
          </Loop>
        );
      case "graph-relayout":
        return (
          <Loop durationInFrames={240}>
            <GraphRelayout theme="dark" />
          </Loop>
        );
      case "agent-run":
        return (
          <Loop durationInFrames={300}>
            <AgentRun theme="dark" />
          </Loop>
        );
      case "code-morph":
        return (
          <Loop durationInFrames={240}>
            <CodeMorph theme="dark" />
          </Loop>
        );
      case "flow-builder":
      default:
        return (
          <Loop durationInFrames={240}>
            <FlowBuilder
              title={title || "System Architecture"}
              workspace={filePath || "RepoTutor"}
              theme="dark"
            />
          </Loop>
        );
    }
  };

  return (
    <AbsoluteFill style={{ backgroundColor: "#0b0b12" }}>
      {renderPreset()}
      {activeBeat?.caption && (
        <div
          style={{
            position: "absolute",
            left: 48,
            right: 48,
            bottom: 24,
            padding: "12px 20px",
            backgroundColor: "rgba(13, 17, 23, 0.88)",
            border: "1px solid #388bfd",
            borderLeft: "5px solid #58a6ff",
            borderRadius: 10,
            color: "#e6edf3",
            fontFamily: "system-ui, -apple-system, sans-serif",
            fontSize: 18,
            lineHeight: 1.4,
            backdropFilter: "blur(8px)",
          }}
        >
          {activeBeat.caption}
        </div>
      )}
    </AbsoluteFill>
  );
};
