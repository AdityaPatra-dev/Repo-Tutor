import React from "react";
import { ArchFlowScene, ArchNodeSpec, ArchEdgeSpec, ArchStep } from "../primitives/ArchFlowScene";
import { COLORS } from "../design/tokens";

const NODES: ArchNodeSpec[] = [
  { id: "main", label: "main.py", subtitle: "CLI & Flow Entry", kind: "terminal", accent: COLORS.input },
  { id: "fetch", label: "FetchRepo", subtitle: "crawl_github_files", kind: "git", accent: COLORS.active },
  { id: "identify", label: "IdentifyAbstractions", subtitle: "LLM + YAML parse", kind: "cpu", accent: COLORS.dataPacket },
  { id: "analyze", label: "AnalyzeRelationships", subtitle: "Dependency graph", kind: "transform", accent: COLORS.warning },
  { id: "order", label: "OrderChapters", subtitle: "Curriculum sequence", kind: "queue", accent: COLORS.active },
  { id: "write", label: "WriteChapters", subtitle: "Markdown output", kind: "file", accent: COLORS.success },
];

const EDGES: ArchEdgeSpec[] = [
  { id: "e1", source: "main", target: "fetch", label: "shared" },
  { id: "e2", source: "fetch", target: "identify", label: "files[]" },
  { id: "e3", source: "identify", target: "analyze", label: "abstractions" },
  { id: "e4", source: "analyze", target: "order", label: "relations" },
  { id: "e5", source: "order", target: "write", label: "chapters" },
];

const STEPS: ArchStep[] = [
  {
    startFrame: 0,
    endFrame: 89,
    cameraFocus: "overview",
    activeNodes: [],
    activeEdges: [],
    caption: "PocketFlow-Tutorial runs a 5-stage linear pipeline orchestrated by main.py.",
  },
  {
    startFrame: 90,
    endFrame: 209,
    cameraFocus: "fetch",
    activeNodes: ["main", "fetch"],
    activeEdges: ["e1"],
    caption: "main.py initializes the shared dict and triggers FetchRepo to crawl source files.",
  },
  {
    startFrame: 210,
    endFrame: 329,
    cameraFocus: "analyze",
    activeNodes: ["identify", "analyze"],
    activeEdges: ["e2", "e3"],
    caption: "IdentifyAbstractions extracts core concepts, then AnalyzeRelationships maps how they interact.",
  },
  {
    startFrame: 330,
    endFrame: 449,
    cameraFocus: "overview",
    activeNodes: ["order", "write"],
    activeEdges: ["e4", "e5"],
    caption: "OrderChapters sequences the curriculum and WriteChapters emits the final tutorial.",
  },
];

export const PocketFlowArchDemo: React.FC = () => {
  return (
    <ArchFlowScene
      title="PocketFlow-Tutorial Architecture"
      subtitle="flow.py · create_tutorial_flow()"
      provenance="static_inference"
      nodes={NODES}
      edges={EDGES}
      steps={STEPS}
    />
  );
};
