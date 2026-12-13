import React from "react";
import {
  AnimationDirectionV2,
  ArchFlowPayload,
  ExecutionTracePayload,
  MagicCodePayload,
  MemoryStatePayload,
  RepoIntroPayload,
  SequenceFlowPayload,
  TerminalDemoPayload,
  DiffEvolutionPayload,
} from "../schema/animationDirection";
import { RepoIntroScene } from "../primitives/RepoIntroScene";
import { ArchFlowScene } from "../primitives/ArchFlowScene";
import { MagicCodeScene } from "../primitives/MagicCodeScene";
import { ExecutionTraceScene } from "../primitives/ExecutionTraceScene";
import { SequenceFlowScene } from "../primitives/SequenceFlowScene";
import { MemoryStateScene } from "../primitives/MemoryStateScene";
import { TerminalDemoScene } from "../primitives/TerminalDemoScene";
import { DiffEvolutionScene } from "../primitives/DiffEvolutionScene";

export const V2SceneRouter: React.FC<AnimationDirectionV2> = (direction) => {
  switch (direction.primitive) {
    case "repo_intro": {
      const p = direction.payload as RepoIntroPayload;
      return (
        <RepoIntroScene
          repoName={p.repoName}
          tagline={p.tagline}
          repoUrl={p.repoUrl}
          previewImageUrl={p.previewImageUrl}
          techStack={p.techStack}
          techStackIcons={p.techStackIcons}
          languageBreakdown={p.languageBreakdown}
          langBarTriggerFrame={p.langBarTriggerFrame}
          provenance={direction.provenance}
          cliCommand={p.cliCommand}
          treeItems={p.treeItems}
          caption={p.caption}
          steps={p.steps}
        />
      );
    }
    case "arch_flow": {
      const p = direction.payload as ArchFlowPayload;
      return (
        <ArchFlowScene
          title={direction.title}
          subtitle={direction.subtitle}
          provenance={direction.provenance}
          nodes={p.nodes}
          edges={p.edges}
          steps={p.steps}
        />
      );
    }
    case "magic_code": {
      const p = direction.payload as MagicCodePayload;
      return (
        <MagicCodeScene
          title={direction.title}
          filePath={p.filePath}
          provenance={direction.provenance}
          language={p.language}
          steps={p.steps}
        />
      );
    }
    case "execution_trace": {
      const p = direction.payload as ExecutionTracePayload;
      return (
        <ExecutionTraceScene
          title={direction.title}
          filePath={p.filePath}
          provenance={direction.provenance}
          code={p.code}
          language={p.language}
          steps={p.steps}
        />
      );
    }
    case "sequence_flow": {
      const p = direction.payload as SequenceFlowPayload;
      return (
        <SequenceFlowScene
          title={direction.title}
          subtitle={direction.subtitle}
          provenance={direction.provenance}
          actors={p.actors}
          messages={p.messages}
        />
      );
    }
    case "memory_state": {
      const p = direction.payload as MemoryStatePayload;
      return (
        <MemoryStateScene
          title={direction.title}
          subtitle={direction.subtitle}
          provenance={direction.provenance}
          steps={p.steps}
        />
      );
    }
    case "terminal_demo": {
      const p = direction.payload as TerminalDemoPayload;
      return (
        <TerminalDemoScene
          title={direction.title}
          subtitle={direction.subtitle}
          provenance={direction.provenance}
          shellLabel={p.shellLabel}
          steps={p.steps}
        />
      );
    }
    case "diff_evolution": {
      const p = direction.payload as DiffEvolutionPayload;
      return (
        <DiffEvolutionScene
          title={direction.title}
          filePath={p.filePath}
          provenance={direction.provenance}
          beforeCode={p.beforeCode}
          afterCode={p.afterCode}
          steps={p.steps}
        />
      );
    }
  }
};
