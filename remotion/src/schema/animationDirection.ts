import type { ProvenanceTag } from "../design/StageShell";
import type { AssetKind } from "../design/AssetIcon";
import type { ArchEdgeSpec, ArchNodeSpec, ArchStep } from "../primitives/ArchFlowScene";
import type { MagicCodeStep } from "../primitives/MagicCodeScene";
import type { ExecutionStep } from "../primitives/ExecutionTraceScene";
import type { SequenceActor, SequenceMessage } from "../primitives/SequenceFlowScene";
import type { MemoryStep } from "../primitives/MemoryStateScene";
import type { RepoTreeItem } from "../primitives/RepoIntroScene";

export type PrimitiveKind =
  | "repo_intro"
  | "arch_flow"
  | "magic_code"
  | "execution_trace"
  | "sequence_flow"
  | "memory_state";

export interface RepoIntroStep {
  startFrame: number;
  endFrame: number;
  activeIndex: number;
  caption: string;
}

export interface TechBadge {
  name: string;
  iconUri?: string;
  triggerFrame?: number;
}

export interface LanguageShare {
  name: string;
  percent: number;
  color: string;
}

export interface RepoIntroPayload {
  repoName: string;
  tagline: string;
  repoUrl?: string;
  previewImageUrl?: string;
  techStack?: string[];
  techStackIcons?: TechBadge[];
  languageBreakdown?: LanguageShare[];
  cliCommand: string;
  caption: string;
  treeItems: RepoTreeItem[];
  steps?: RepoIntroStep[];
}

export interface ArchFlowPayload {
  nodes: ArchNodeSpec[];
  edges: ArchEdgeSpec[];
  steps: ArchStep[];
}

export interface MagicCodePayload {
  filePath: string;
  language?: string;
  steps: MagicCodeStep[];
}

export interface ExecutionTracePayload {
  filePath: string;
  language?: string;
  code: string;
  steps: ExecutionStep[];
}

export interface SequenceFlowPayload {
  actors: SequenceActor[];
  messages: SequenceMessage[];
}

export interface MemoryStatePayload {
  steps: MemoryStep[];
}

export interface AnimationDirectionV2 {
  schemaVersion: "2.0";
  sceneId: string;
  primitive: PrimitiveKind;
  title: string;
  subtitle?: string;
  provenance: ProvenanceTag;
  fps: 30;
  durationFrames: number;
  payload:
    | RepoIntroPayload
    | ArchFlowPayload
    | MagicCodePayload
    | ExecutionTracePayload
    | SequenceFlowPayload
    | MemoryStatePayload;
}

export type { AssetKind };
