import React from "react";
import { AbsoluteFill, Composition, Sequence } from "remotion";
import { CodeWalkthrough } from "./components/CodeWalkthrough";
import { FolderTree } from "./components/FolderTree";
import { ContributeTerminal } from "./components/ContributeTerminal";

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
  const totalFrames = Math.max(30, Math.round((props.durationSec || 10) * fps));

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

  const introFrames = Math.min(45, Math.floor(totalFrames * 0.2));
  return (
    <AbsoluteFill style={{ backgroundColor: "#0d1117", color: "#e6edf3" }}>
      <Sequence from={0} durationInFrames={introFrames}>
        <FolderTree
          title={props.title || "Code Walkthrough"}
          filePath={props.filePath || "src/main.py"}
        />
      </Sequence>
      <Sequence from={introFrames} durationInFrames={Math.max(15, totalFrames - introFrames)}>
        <CodeWalkthrough
          code={props.code || ""}
          language={props.language || "python"}
          filePath={props.filePath || "src/main.py"}
          highlightLines={props.highlightLines || []}
          beats={props.beats || []}
          sceneId={props.sceneId || "scene"}
          title={props.title || ""}
        />
      </Sequence>
    </AbsoluteFill>
  );
};

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="RepoTutorScene"
      component={RepoTutorScene}
      durationInFrames={300}
      fps={30}
      width={1280}
      height={720}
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
          durationInFrames: Math.max(30, Math.round(sec * 30)),
        };
      }}
    />
  );
};
