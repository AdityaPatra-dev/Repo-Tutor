import React from "react";
import { AbsoluteFill, Composition } from "remotion";
import { linearTiming, TransitionSeries } from "@remotion/transitions";
import { slide } from "@remotion/transitions/slide";
import { CodeWalkthrough } from "./components/CodeWalkthrough";
import { FolderTree } from "./components/FolderTree";
import { ContributeTerminal } from "./components/ContributeTerminal";
import { RemocnSceneRouter } from "./components/RemocnSceneRouter";
import { V2SceneRouter } from "./components/V2SceneRouter";
import { AnimationDirectionV2 } from "./schema/animationDirection";
import { DesignSystemPreview } from "./design/DesignSystemPreview";
import { FetchRepoMilestone } from "./milestones/FetchRepoMilestone";
import { PocketFlowArchDemo } from "./milestones/PocketFlowArchDemo";
import { MagicCodeDemo } from "./milestones/MagicCodeDemo";
import { SequenceDemo, MemoryDemo, RepoIntroDemo } from "./milestones/RemainingPrimitivesDemo";

export interface CodeBeat {
  startSec: number;
  endSec: number;
  caption: string;
  highlightLines: number[];
}

export interface SceneProps {
  code?: string;
  language?: string;
  filePath?: string;
  iconUri?: string;
  remocnPreset?: string;
  flowNodes?: string[];
  flowEdges?: [string, string, string][];
  highlightLines?: number[];
  beats?: CodeBeat[];
  title?: string;
  durationSec?: number;
  sceneId?: string;
  sceneKind?: string;
  setupCommands?: string[];
  testCommands?: string[];
}

export const RepoTutorScene: React.FC<SceneProps> = (props) => {
  const fps = 30;
  const totalFrames = Math.max(45, Math.round((props.durationSec || 10) * fps));

  if (props.remocnPreset) {
    return (
      <RemocnSceneRouter
        preset={props.remocnPreset}
        title={props.title}
        code={props.code}
        filePath={props.filePath}
        flowNodes={props.flowNodes}
        flowEdges={props.flowEdges}
        beats={props.beats || []}
      />
    );
  }

  if (props.sceneKind === "contribute") {
    return (
      <AbsoluteFill style={{ backgroundColor: "#0d1117", color: "#e6edf3" }}>
        <ContributeTerminal
          sceneId={props.sceneId || "contribute"}
          setupCommands={props.setupCommands || []}
          testCommands={props.testCommands || []}
        />
      </AbsoluteFill>
    );
  }

  const transitionFrames = 15;
  const introFrames = Math.min(45, Math.floor(totalFrames * 0.16));
  const codeFrames = Math.max(30, totalFrames - introFrames + transitionFrames);

  return (
    <AbsoluteFill style={{ backgroundColor: "#0d1117", color: "#e6edf3" }}>
      <TransitionSeries>
        <TransitionSeries.Sequence durationInFrames={introFrames}>
          <FolderTree
            title={props.title || "Code Walkthrough"}
            filePath={props.filePath || "src/main.py"}
          />
        </TransitionSeries.Sequence>
        <TransitionSeries.Transition
          presentation={slide({ direction: "from-right" })}
          timing={linearTiming({ durationInFrames: transitionFrames })}
        />
        <TransitionSeries.Sequence durationInFrames={codeFrames}>
          <CodeWalkthrough
            code={props.code || ""}
            language={props.language || "python"}
            filePath={props.filePath || "src/main.py"}
            iconUri={props.iconUri}
            highlightLines={props.highlightLines || []}
            beats={props.beats || []}
            sceneId={props.sceneId || "scene"}
            title={props.title || ""}
          />
        </TransitionSeries.Sequence>
      </TransitionSeries>
    </AbsoluteFill>
  );
};

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="RepoTutorScene"
        component={RepoTutorScene}
        durationInFrames={300}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={{
          code: "def hello():\n    return 'RepoTutor'",
          language: "python",
          filePath: "src/main.py",
          highlightLines: [1, 2],
          title: "Code Walkthrough",
          durationSec: 10,
          sceneId: "demo",
        }}
        calculateMetadata={({ props }) => {
          const sec = Number(props.durationSec || 10);
          return {
            durationInFrames: Math.max(45, Math.round(sec * 30)),
          };
        }}
      />
      <Composition
        id="DesignSystemPreview"
        component={DesignSystemPreview}
        durationInFrames={30}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="FetchRepoMilestone"
        component={FetchRepoMilestone}
        durationInFrames={450}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="PocketFlowArchDemo"
        component={PocketFlowArchDemo}
        durationInFrames={450}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="MagicCodeDemo"
        component={MagicCodeDemo}
        durationInFrames={360}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="SequenceDemo"
        component={SequenceDemo}
        durationInFrames={300}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="MemoryDemo"
        component={MemoryDemo}
        durationInFrames={240}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="RepoIntroDemo"
        component={RepoIntroDemo}
        durationInFrames={150}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="RepoTutorV2Scene"
        component={V2SceneRouter as unknown as React.FC<Record<string, unknown>>}
        durationInFrames={300}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={{
          schemaVersion: "2.0",
          sceneId: "v2_default",
          primitive: "repo_intro",
          title: "Repo-Tutor V2",
          provenance: "static_inference",
          fps: 30,
          durationFrames: 150,
          payload: {
            repoName: "Repo-Tutor",
            tagline: "Code-first motion explainer",
            cliCommand: "python -m src.cli",
            caption: "Repo-Tutor V2",
            treeItems: [{ path: "src/cli.py", role: "CLI entry", kind: "terminal", highlight: true }],
          },
        } as unknown as Record<string, unknown>}
        calculateMetadata={({ props }) => {
          const d = props as unknown as AnimationDirectionV2;
          return {
            durationInFrames: Math.max(30, Number(d.durationFrames || 150)),
          };
        }}
      />
    </>
  );
};
