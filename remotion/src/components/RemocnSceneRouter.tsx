import React from "react";
import { AbsoluteFill, Loop, useCurrentFrame, useVideoConfig } from "remotion";
import type { CodeBeat } from "../Root";
import { AgentRun } from "../remocn/agent-run";
import { BranchTree } from "../remocn/branch-tree";
import { CodeMorph } from "../remocn/code-morph";
import { DeployPipeline } from "../remocn/deploy-pipeline";
import { FlowBuilder, type FlowIcon, type FlowNode } from "../remocn/flow-builder";
import { GraphRelayout } from "../remocn/graph-relayout";
import { NeuralPulse } from "../remocn/neural-pulse";
import { SankeyFlow } from "../remocn/sankey-flow";

interface RemocnRouterProps {
  preset: string;
  title?: string;
  code?: string;
  filePath?: string;
  flowNodes?: string[];
  flowEdges?: [string, string, string][];
  beats?: CodeBeat[];
}

const FLOW_ICONS: FlowIcon[] = ["bolt", "kite", "split", "hash", "sheet"];
const FLOW_COLORS = ["#f97316", "#38bdf8", "#a855f7", "#22c55e", "#eab308"];

function buildRealFlowNodes(
  rawNodes: string[] = [],
  rawEdges: [string, string, string][] = []
): FlowNode[] | undefined {
  const unique = Array.from(new Set(rawNodes)).slice(0, 5);
  if (unique.length < 2) return undefined;

  const idByName = new Map<string, string>();
  unique.forEach((n, i) => idByName.set(n, `n${i}`));

  return unique.map((name, i) => {
    const shortName = name.split("/").pop() || name;
    const targets = rawEdges
      .filter(([src, dst]) => src === name && idByName.has(dst))
      .map(([, dst]) => idByName.get(dst)!);
    const next =
      targets.length > 0
        ? targets.slice(0, 2)
        : i < unique.length - 1
          ? [`n${i + 1}`]
          : [];
    return {
      id: `n${i}`,
      title: shortName.slice(0, 20),
      subtitle: name.slice(0, 26),
      icon: FLOW_ICONS[i % FLOW_ICONS.length],
      color: FLOW_COLORS[i % FLOW_COLORS.length],
      duration: `${(0.2 + i * 0.3).toFixed(1)}s`,
      next,
    };
  });
}

export const RemocnSceneRouter: React.FC<RemocnRouterProps> = ({
  preset,
  title,
  filePath,
  flowNodes = [],
  flowEdges = [],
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

  const realFlowNodes = React.useMemo(
    () => buildRealFlowNodes(flowNodes, flowEdges),
    [flowNodes, flowEdges]
  );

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
              nodes={realFlowNodes}
              title={title || "System Architecture"}
              workspace={filePath || "RepoTutor"}
              toast="Pipeline verified"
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
            left: 56,
            right: 56,
            bottom: 28,
            padding: "14px 24px",
            backgroundColor: "rgba(13, 17, 23, 0.90)",
            border: "1px solid #388bfd",
            borderLeft: "6px solid #58a6ff",
            borderRadius: 12,
            color: "#e6edf3",
            fontFamily: "system-ui, -apple-system, sans-serif",
            fontSize: 22,
            lineHeight: 1.42,
            backdropFilter: "blur(8px)",
          }}
        >
          {activeBeat.caption}
        </div>
      )}
    </AbsoluteFill>
  );
};
