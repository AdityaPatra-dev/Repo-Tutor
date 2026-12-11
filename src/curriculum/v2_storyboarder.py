"""
Repo-Tutor V2 Storyboarder & Visual Director
--------------------------------------------
Stage 4: Converts repo evidence + SceneSpec into a validated
AnimationDirectionV2 JSON contract for the 6 Remotion primitives.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from src.config import SceneSpec
from src.curriculum.v2_schema import (
    AnimationDirectionV2,
    ArchEdgeV2,
    ArchFlowPayload,
    ArchNodeV2,
    ArchStepV2,
    EvidenceRefV2,
    ExecutionStepV2,
    ExecutionTracePayload,
    RepoIntroPayload,
    RepoTreeItemV2,
    StateEntryV2,
    validate_direction,
)


def _extract_code(repo_dir: Path, file_path: str, start_line: int, end_line: int, max_lines: int = 20, max_cols: int = 76) -> str:
    target = (repo_dir / file_path).resolve()
    if not target.is_file():
        return f"# Source unavailable: {file_path}"
    lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    s = max(1, start_line) - 1
    e = min(len(lines), end_line, s + max_lines)
    clipped = [
        (ln[: max_cols - 3] + "...") if len(ln) > max_cols else ln
        for ln in lines[s:e]
    ]
    return "\n".join(clipped)


def build_deterministic_direction(
    scene: SceneSpec,
    repo_dir: Path,
    fps: int = 30,
) -> AnimationDirectionV2:
    """
    Build a guaranteed-valid AnimationDirectionV2 from a SceneSpec and repo_dir
    when no LLM-directed storyboard is supplied or as a validated fallback.
    """
    duration_frames = max(90, int(round((scene.duration_sec or 12.0) * fps)))
    ev_refs = [
        EvidenceRefV2(
            file_path=e.file_path,
            start_line=max(1, e.start_line),
            end_line=max(1, e.end_line),
            symbol=getattr(e, "symbol", None),
        )
        for e in (scene.evidence or [])
    ]

    # 1. Architecture / data-flow scenes -> ArchFlowPayload
    raw_nodes = scene.visual_brief.get("nodes") or []
    if scene.scene_kind in ("architecture", "overview", "data_flow") and raw_nodes:
        nodes = [
            ArchNodeV2(
                id=f"n{i}",
                label=str(name)[:28],
                subtitle=str(name)[:32],
                kind="module",
            )
            for i, name in enumerate(raw_nodes[:8])
        ]
        id_by_label = {n.label: n.id for n in nodes}
        edges: list[ArchEdgeV2] = []
        for idx, edge in enumerate(scene.visual_brief.get("edges") or []):
            if isinstance(edge, (list, tuple)) and len(edge) >= 2:
                src = id_by_label.get(str(edge[0])[:28])
                dst = id_by_label.get(str(edge[1])[:28])
                if src and dst and src != dst:
                    lbl = str(edge[2])[:14] if len(edge) > 2 else None
                    edges.append(ArchEdgeV2(id=f"e{idx}", source=src, target=dst, label=lbl))
        if not edges and len(nodes) > 1:
            edges = [
                ArchEdgeV2(id=f"e{i}", source=nodes[i].id, target=nodes[i + 1].id)
                for i in range(len(nodes) - 1)
            ]

        step_count = max(1, len(scene.beats or []))
        step_len = max(30, duration_frames // step_count)
        steps: list[ArchStepV2] = []
        for i in range(step_count):
            start_f = i * step_len
            end_f = duration_frames - 1 if i == step_count - 1 else (i + 1) * step_len - 1
            caption = scene.beats[i].text if scene.beats and i < len(scene.beats) else scene.title
            focus_node = nodes[min(i, len(nodes) - 1)].id
            steps.append(
                ArchStepV2(
                    startFrame=start_f,
                    endFrame=end_f,
                    caption=caption,
                    activeNodes=[focus_node],
                    activeEdges=[edges[min(i, len(edges) - 1)].id] if edges else [],
                    cameraFocus="overview" if i == 0 or i == step_count - 1 else focus_node,
                )
            )

        return AnimationDirectionV2(
            sceneId=scene.scene_id,
            primitive="arch_flow",
            title=scene.title,
            subtitle=ev_refs[0].file_path if ev_refs else None,
            provenance="static_inference",
            durationFrames=duration_frames,
            evidence=ev_refs,
            payload=ArchFlowPayload(nodes=nodes, edges=edges, steps=steps),
        )

    # 2. Code / concept scenes with evidence -> ExecutionTracePayload
    if ev_refs:
        ev = ev_refs[0]
        code = _extract_code(repo_dir, ev.file_path, ev.start_line, ev.end_line)
        total_lines = max(1, len(code.splitlines()))
        beats = scene.beats or []
        step_count = max(1, len(beats))
        step_len = max(30, duration_frames // step_count)
        exec_steps: list[ExecutionStepV2] = []
        for i in range(step_count):
            start_f = i * step_len
            end_f = duration_frames - 1 if i == step_count - 1 else (i + 1) * step_len - 1
            hl_start = min(total_lines, max(1, int(i * total_lines / step_count) + 1))
            hl_end = min(total_lines, hl_start + 3)
            caption = beats[i].text if i < len(beats) else scene.title
            exec_steps.append(
                ExecutionStepV2(
                    startFrame=start_f,
                    endFrame=end_f,
                    highlightLines=list(range(hl_start, hl_end + 1)),
                    caption=caption,
                    focusTarget="code" if i % 2 == 1 else "overview",
                    edgeLabel=f"step {i + 1}",
                    inputEntries=[StateEntryV2(key="source", value=ev.file_path, status="read")],
                    outputEntries=[
                        StateEntryV2(
                            key="lines",
                            value=f"{ev.start_line + hl_start - 1}-{ev.start_line + hl_end - 1}",
                            status="added",
                        )
                    ],
                )
            )
        return AnimationDirectionV2(
            sceneId=scene.scene_id,
            primitive="execution_trace",
            title=scene.title,
            subtitle=f"{ev.file_path}:{ev.start_line}-{ev.end_line}",
            provenance="static_inference",
            durationFrames=duration_frames,
            evidence=ev_refs,
            payload=ExecutionTracePayload(
                filePath=ev.file_path,
                language="python" if ev.file_path.endswith(".py") else "typescript",
                code=code,
                steps=exec_steps,
            ),
        )

    # 3. Fallback -> RepoIntroPayload
    return AnimationDirectionV2(
        sceneId=scene.scene_id,
        primitive="repo_intro",
        title=scene.title,
        subtitle=repo_dir.name,
        provenance="static_inference",
        durationFrames=duration_frames,
        evidence=ev_refs,
        payload=RepoIntroPayload(
            repoName=repo_dir.name,
            tagline=scene.title,
            cliCommand=f"cd {repo_dir.name}",
            caption=scene.narration_script[:160] or scene.title,
            treeItems=[RepoTreeItemV2(path="README.md", role="Project entry", kind="file", highlight=True)],
        ),
    )


def parse_and_validate_direction(
    raw_json: str | dict[str, Any],
    repo_dir: Optional[Path] = None,
) -> tuple[Optional[AnimationDirectionV2], list[str]]:
    """Parse an LLM-emitted AnimationDirectionV2 JSON and validate evidence + conflicts."""
    try:
        data = json.loads(raw_json) if isinstance(raw_json, str) else raw_json
        direction = AnimationDirectionV2.model_validate(data)
    except Exception as exc:
        return None, [f"Schema validation error: {exc}"]

    errors = validate_direction(direction, repo_dir=repo_dir)
    if errors:
        return None, errors
    return direction, []
