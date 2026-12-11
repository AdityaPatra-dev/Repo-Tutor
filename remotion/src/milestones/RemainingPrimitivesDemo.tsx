import React from "react";
import { SequenceFlowScene } from "../primitives/SequenceFlowScene";
import { MemoryStateScene } from "../primitives/MemoryStateScene";
import { RepoIntroScene } from "../primitives/RepoIntroScene";
import { COLORS } from "../design/tokens";

export const SequenceDemo: React.FC = () => (
  <SequenceFlowScene
    title="Async Pipeline & LLM Cache Sequence"
    subtitle="main.py → flow.py → utils/call_llm.py"
    provenance="static_inference"
    actors={[
      { id: "cli", label: "CLI", subtitle: "main.py", kind: "terminal", accent: COLORS.input },
      { id: "flow", label: "TutorialFlow", subtitle: "flow.py", kind: "queue", accent: COLORS.active },
      { id: "llm", label: "call_llm()", subtitle: "utils/call_llm.py", kind: "cpu", accent: COLORS.dataPacket },
      { id: "cache", label: "Disk Cache", subtitle: "llm_cache.json", kind: "database", accent: COLORS.success },
    ]}
    messages={[
      {
        id: "m1",
        from: "cli",
        to: "flow",
        label: "flow.run(shared)",
        kind: "request",
        startFrame: 0,
        caption: "main.py hands the shared context dictionary to TutorialFlow.",
      },
      {
        id: "m2",
        from: "flow",
        to: "llm",
        label: "identify_abstractions()",
        kind: "request",
        startFrame: 60,
        caption: "IdentifyAbstractions formats source files and invokes call_llm().",
      },
      {
        id: "m3",
        from: "llm",
        to: "cache",
        label: "lookup(prompt_hash)",
        kind: "request",
        startFrame: 120,
        caption: "call_llm() checks the local JSON cache before making a network call.",
      },
      {
        id: "m4",
        from: "cache",
        to: "llm",
        label: "HIT -> cached YAML",
        kind: "response",
        startFrame: 180,
        caption: "On a cache hit, the stored YAML response returns immediately.",
      },
      {
        id: "m5",
        from: "llm",
        to: "flow",
        label: "shared['abstractions']",
        kind: "response",
        startFrame: 240,
        caption: "Parsed abstractions are stored on shared for the next node.",
      },
    ]}
  />
);

export const MemoryDemo: React.FC = () => (
  <MemoryStateScene
    title="Shared Reference Mutation Across Nodes"
    subtitle="shared dict in PocketFlow"
    provenance="observed"
    steps={[
      {
        startFrame: 0,
        endFrame: 119,
        caption: "Initially, main.py passes a shared dict reference containing only repo_url.",
        stackVars: [
          { name: "shared", refId: "dict#0x1a", accent: COLORS.input },
          { name: "node", inlineValue: "FetchRepo()" },
        ],
        heapObjects: [
          {
            id: "dict#0x1a",
            typeLabel: "dict (shared)",
            entries: [
              { key: "repo_url", value: '".../Repo-Tutor"' },
              { key: "files", value: "[]" },
            ],
          },
        ],
      },
      {
        startFrame: 120,
        endFrame: 239,
        caption: "FetchRepo mutates the same heap dictionary in place, adding crawled files.",
        stackVars: [
          { name: "shared", refId: "dict#0x1a", accent: COLORS.success },
          { name: "prep_res", refId: "dict#0x2b", accent: COLORS.dataPacket },
        ],
        heapObjects: [
          {
            id: "dict#0x1a",
            typeLabel: "dict (shared)",
            entries: [
              { key: "repo_url", value: '".../Repo-Tutor"' },
              { key: "files", value: "14 files", changed: true },
            ],
          },
          {
            id: "dict#0x2b",
            typeLabel: "dict (prep_res)",
            entries: [
              { key: "project_name", value: '"Repo-Tutor"', changed: true },
            ],
          },
        ],
      },
    ]}
  />
);

export const RepoIntroDemo: React.FC = () => (
  <RepoIntroScene
    repoName="PocketFlow-Tutorial"
    tagline="Turns any GitHub repository into a structured, beginner-friendly tutorial."
    provenance="static_inference"
    cliCommand="python main.py --repo https://github.com/org/Repo-Tutor"
    caption="Every run starts in main.py, wires the node graph in flow.py, and executes each stage in nodes.py."
    treeItems={[
      { path: "main.py", role: "Parses CLI flags & runs flow", kind: "terminal", highlight: true },
      { path: "flow.py", role: "Connects the 5-node pipeline", kind: "git" },
      { path: "nodes.py", role: "Fetch, Identify, Analyze, Write", kind: "file" },
      { path: "utils/call_llm.py", role: "Cached LLM wrapper", kind: "cpu" },
    ]}
  />
);
