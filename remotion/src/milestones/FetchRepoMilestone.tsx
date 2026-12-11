import React from "react";
import { ExecutionTraceScene, ExecutionStep } from "../primitives/ExecutionTraceScene";

const FETCH_REPO_CODE = `class FetchRepo(Node):
    def prep(self, shared):
        repo_url = shared.get("repo_url")
        local_dir = shared.get("local_dir")
        project_name = shared.get("project_name")

        if not project_name:
            if repo_url:
                project_name = repo_url.split("/")[-1].replace(".git", "")
            else:
                project_name = os.path.basename(os.path.abspath(local_dir))
            shared["project_name"] = project_name

        return {
            "repo_url": repo_url,
            "project_name": project_name,
        }`;

const STEPS: ExecutionStep[] = [
  {
    startFrame: 0,
    endFrame: 104,
    highlightLines: [2, 3, 4, 5],
    focusTarget: "overview",
    edgeLabel: "read shared keys",
    caption: "FetchRepo.prep() reads repo_url, local_dir, and project_name from the shared store.",
    inputEntries: [
      { key: "repo_url", value: '"https://github.com/org/Repo-Tutor.git"', status: "read" },
      { key: "local_dir", value: "None", status: "read" },
      { key: "project_name", value: "None", status: "read" },
    ],
    outputEntries: [
      { key: "repo_url", value: '"https://github.com/org/Repo-Tutor.git"', status: "unchanged" },
      { key: "project_name", value: "pending derivation...", status: "unchanged" },
    ],
  },
  {
    startFrame: 105,
    endFrame: 224,
    highlightLines: [7, 8, 9],
    focusTarget: "code",
    edgeLabel: "split('/')[-1]",
    caption: "Because project_name is missing, it extracts 'Repo-Tutor' from the repository URL.",
    inputEntries: [
      { key: "repo_url", value: '"https://github.com/org/Repo-Tutor.git"', status: "read" },
      { key: "local_dir", value: "None", status: "unchanged" },
      { key: "project_name", value: "None", status: "read" },
    ],
    outputEntries: [
      { key: "repo_url", value: '"https://github.com/org/Repo-Tutor.git"', status: "unchanged" },
      { key: "project_name", value: '"Repo-Tutor"', status: "added" },
    ],
  },
  {
    startFrame: 225,
    endFrame: 339,
    highlightLines: [12],
    focusTarget: "state",
    edgeLabel: "mutate shared",
    caption: "It writes the derived project_name back into shared so downstream nodes can reuse it.",
    inputEntries: [
      { key: "repo_url", value: '"https://github.com/org/Repo-Tutor.git"', status: "unchanged" },
      { key: "local_dir", value: "None", status: "unchanged" },
      { key: "project_name", value: '"Repo-Tutor"', status: "updated" },
    ],
    outputEntries: [
      { key: "repo_url", value: '"https://github.com/org/Repo-Tutor.git"', status: "added" },
      { key: "project_name", value: '"Repo-Tutor"', status: "added" },
    ],
  },
  {
    startFrame: 340,
    endFrame: 449,
    highlightLines: [14, 15, 16, 17],
    focusTarget: "overview",
    edgeLabel: "return prep_res",
    caption: "Finally, prep() returns the clean payload that FetchRepo.exec() needs to crawl the repo.",
    inputEntries: [
      { key: "repo_url", value: '"https://github.com/org/Repo-Tutor.git"', status: "unchanged" },
      { key: "local_dir", value: "None", status: "unchanged" },
      { key: "project_name", value: '"Repo-Tutor"', status: "unchanged" },
    ],
    outputEntries: [
      { key: "repo_url", value: '"https://github.com/org/Repo-Tutor.git"', status: "added" },
      { key: "project_name", value: '"Repo-Tutor"', status: "added" },
    ],
  },
];

export const FetchRepoMilestone: React.FC = () => {
  return (
    <ExecutionTraceScene
      title="How FetchRepo Prepares Context"
      filePath="nodes.py:22-35"
      provenance="static_inference"
      code={FETCH_REPO_CODE}
      language="python"
      steps={STEPS}
    />
  );
};
