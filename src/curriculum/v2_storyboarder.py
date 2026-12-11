"""
Repo-Tutor V2 Storyboarder & Visual Director
--------------------------------------------
Stage 4: Converts repo evidence + SceneSpec into a validated
AnimationDirectionV2 JSON contract for the 6 Remotion primitives.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Optional

from src.audio.word_sync import SceneTimingTrack, VisualCue, resolve_cues_to_events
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
    RepoIntroStepV2,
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


def _extract_code_facts(code_slice: str) -> list[StateEntryV2]:
    """Extract real static symbol/assignment facts from a code slice for display."""
    facts: list[StateEntryV2] = []
    for ln in code_slice.splitlines():
        stripped = ln.strip()
        m_def = re.match(r"^(?:async\s+)?def\s+([A-Za-z_]\w*)\s*\(([^)]*)\)", stripped)
        if m_def:
            params = m_def.group(2).strip() or "()"
            facts.append(StateEntryV2(key=f"def {m_def.group(1)}", value=params[:32], status="read"))
            continue
        m_cls = re.match(r"^class\s+([A-Za-z_]\w*)", stripped)
        if m_cls:
            facts.append(StateEntryV2(key="class", value=m_cls.group(1), status="read"))
            continue
        m_assign = re.match(r"^([A-Za-z_]\w*(?:\[[^\]]+\])?)\s*=\s*(.+)$", stripped)
        if m_assign and not stripped.startswith(("if ", "elif ", "return ")):
            facts.append(
                StateEntryV2(key=m_assign.group(1)[:22], value=m_assign.group(2)[:30], status="added")
            )
    return facts[:4]


def _github_opengraph_url(repo_url: Optional[str]) -> Optional[str]:
    if not repo_url:
        return None
    m = re.match(r"https?://github\.com/([^/]+)/([^/]+?)(?:\.git)?/?$", repo_url.strip())
    if not m:
        return None
    return f"https://opengraph.githubassets.com/1/{m.group(1)}/{m.group(2)}"


def _extract_spoken_nodes(narration: str) -> list[str]:
    """Extract ordered CamelCase symbol names explicitly mentioned in narration."""
    candidates = re.findall(r"\b([A-Z][a-zA-Z0-9]{2,}[A-Z][a-zA-Z0-9]*)\b", narration or "")
    seen: list[str] = []
    for c in candidates:
        if c not in seen and c not in ("PocketFlow", "GitHub", "ZacharyLLM", "RepoTutor"):
            seen.append(c)
    return seen[:8]


def _shorten_caption(text: str, limit: int = 165) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: limit - 3].rsplit(" ", 1)[0] + "..."


def build_deterministic_direction(
    scene: SceneSpec,
    repo_dir: Path,
    fps: int = 30,
    timing_track: Optional[SceneTimingTrack] = None,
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

    # 0. Whole-Repo Overview & File Tree scene -> RepoIntroPayload with GitHub preview + timed tree walk
    if scene.scene_kind == "overview" and scene.visual_brief.get("tree_items"):
        raw_items = scene.visual_brief.get("tree_items") or []
        tree_items = [
            RepoTreeItemV2(
                path=str(it.get("path", "")),
                role=str(it.get("role", "Repository item")),
                kind=it.get("kind", "file") if it.get("kind") in ("folder", "file", "terminal", "git", "cpu", "module") else "file",
                highlight=(idx == 0),
            )
            for idx, it in enumerate(raw_items[:8])
        ]
        setup_cmds = scene.visual_brief.get("setup_commands") or []
        repo_url = scene.visual_brief.get("repo_url")
        cli_cmd = setup_cmds[0] if setup_cmds else f"git clone {repo_url}" if repo_url else f"cd {repo_dir.name}"
        cues = [
            VisualCue(
                cue_id=f"tree_{idx}",
                spoken_text=item.path.strip("/").split(".")[0],
                target_id=str(idx),
                caption=_shorten_caption(f"{item.path} — {item.role}"),
                action="highlight",
                lifecycle="persistent",
                end_behavior="return_to_normal",
            )
            for idx, item in enumerate(tree_items)
        ]
        if timing_track and cues:
            timed = resolve_cues_to_events(timing_track, cues, fps=fps)
            duration_frames = max(duration_frames, timed[-1].end_frame + 1)
            intro_steps = [
                RepoIntroStepV2(
                    startFrame=ev.start_frame,
                    endFrame=ev.end_frame,
                    activeIndex=int(ev.target_id),
                    caption=ev.caption,
                )
                for ev in timed
            ]
        else:
            step_len = max(30, duration_frames // max(1, len(tree_items)))
            intro_steps = [
                RepoIntroStepV2(
                    startFrame=i * step_len,
                    endFrame=duration_frames - 1 if i == len(tree_items) - 1 else (i + 1) * step_len - 1,
                    activeIndex=i,
                    caption=_shorten_caption(f"{tree_items[i].path} — {tree_items[i].role}"),
                )
                for i in range(len(tree_items))
            ]
        return AnimationDirectionV2(
            sceneId=scene.scene_id,
            primitive="repo_intro",
            title=scene.title,
            subtitle=repo_url or repo_dir.name,
            provenance="static_inference",
            durationFrames=duration_frames,
            evidence=ev_refs,
            payload=RepoIntroPayload(
                repoName=repo_dir.name,
                tagline=scene.learning_objective or scene.title,
                repoUrl=repo_url,
                previewImageUrl=_github_opengraph_url(repo_url),
                cliCommand=cli_cmd,
                caption=_shorten_caption(scene.narration_script or scene.title),
                treeItems=tree_items,
                steps=intro_steps,
            ),
        )

    # 1. Contribute / CLI Setup scenes -> RepoIntroPayload with real setup & test commands
    if scene.scene_kind == "contribute":
        setup_cmds = scene.visual_brief.get("setup_commands") or []
        test_cmds = scene.visual_brief.get("test_commands") or []
        cli_cmd = setup_cmds[0] if setup_cmds else (test_cmds[0] if test_cmds else f"cd {repo_dir.name}")
        tree_items = [
            RepoTreeItemV2(path=cmd, role="Setup command", kind="terminal", highlight=True)
            for cmd in setup_cmds[:2]
        ] + [
            RepoTreeItemV2(path=cmd, role="Verify changes", kind="terminal", highlight=False)
            for cmd in test_cmds[:2]
        ] + [
            RepoTreeItemV2(path=ev.file_path, role="First file to explore", kind="file", highlight=False)
            for ev in ev_refs[:2]
        ]
        if not tree_items:
            tree_items = [RepoTreeItemV2(path="README.md", role="Project entry", kind="file", highlight=True)]
        return AnimationDirectionV2(
            sceneId=scene.scene_id,
            primitive="repo_intro",
            title=scene.title,
            subtitle=f"{repo_dir.name} · Quickstart",
            provenance="static_inference",
            durationFrames=duration_frames,
            evidence=ev_refs,
            payload=RepoIntroPayload(
                repoName=repo_dir.name,
                tagline=scene.learning_objective or scene.title,
                cliCommand=cli_cmd,
                caption=(scene.narration_script[:160] + "...") if len(scene.narration_script) > 163 else (scene.narration_script or scene.title),
                treeItems=tree_items[:6],
            ),
        )

    # 2. Architecture / data-flow scenes -> ArchFlowPayload
    spoken_symbols = _extract_spoken_nodes(scene.narration_script)
    raw_nodes = spoken_symbols if len(spoken_symbols) >= 3 else (scene.visual_brief.get("nodes") or [])
    if scene.scene_kind in ("architecture", "overview", "data_flow") and raw_nodes:
        nodes = [
            ArchNodeV2(
                id=f"n{i}",
                label=str(name)[:28],
                subtitle="Pipeline stage" if len(spoken_symbols) >= 3 else str(name)[:32],
                kind="cpu" if len(spoken_symbols) >= 3 else "module",
            )
            for i, name in enumerate(raw_nodes[:8])
        ]
        id_by_label = {n.label: n.id for n in nodes}
        edges: list[ArchEdgeV2] = []
        if len(spoken_symbols) < 3:
            for idx, edge in enumerate(scene.visual_brief.get("edges") or []):
                if isinstance(edge, (list, tuple)) and len(edge) >= 2:
                    src = id_by_label.get(str(edge[0])[:28])
                    dst = id_by_label.get(str(edge[1])[:28])
                    if src and dst and src != dst:
                        lbl = str(edge[2])[:14] if len(edge) > 2 else None
                        edges.append(ArchEdgeV2(id=f"e{idx}", source=src, target=dst, label=lbl))
        if not edges and len(nodes) > 1:
            edges = [
                ArchEdgeV2(id=f"e{i}", source=nodes[i].id, target=nodes[i + 1].id, label="next" if len(spoken_symbols) >= 3 else None)
                for i in range(len(nodes) - 1)
            ]

        cues: list[VisualCue] = []
        if timing_track and len(spoken_symbols) >= 3:
            # One timed cue per spoken pipeline node so every named node lights up on cue
            cues.append(
                VisualCue(
                    cue_id="cue_intro",
                    spoken_text=(scene.narration_script.split()[0] if scene.narration_script else nodes[0].label),
                    target_id="overview",
                    caption=_shorten_caption(scene.narration_script.split(".")[0] + "."),
                    action="reveal",
                    lifecycle="persistent",
                    end_behavior="persist",
                )
            )
            for n_idx, node in enumerate(nodes):
                edge_id = edges[min(n_idx, len(edges) - 1)].id if edges else None
                cues.append(
                    VisualCue(
                        cue_id=f"cue_{node.id}",
                        spoken_text=node.label,
                        target_id=node.id,
                        caption=_shorten_caption(f"{node.label} executes stage {n_idx + 1} of the pipeline."),
                        action="highlight",
                        lifecycle="persistent",
                        end_behavior="return_to_normal",
                        edge_id=edge_id,
                    )
                )
        elif timing_track and scene.narration_script:
            # Split narration into clause-level cues linked to matching nodes & edges
            clauses = [c.strip() for c in re.split(r"(?<=[.!?;—])\s+", scene.narration_script) if len(c.strip()) > 12]
            for c_idx, clause in enumerate(clauses[:8]):
                lowered = clause.lower()
                matched_node = next(
                    (n.id for n in nodes if n.label.lower().replace(".py", "") in lowered),
                    nodes[min(c_idx, len(nodes) - 1)].id,
                )
                matched_edge = next(
                    (e.id for e in edges if e.target == matched_node or e.source == matched_node),
                    edges[min(c_idx, len(edges) - 1)].id if edges else None,
                )
                cues.append(
                    VisualCue(
                        cue_id=f"cue_{c_idx}",
                        spoken_text=clause[:60],
                        target_id="overview" if c_idx == 0 else matched_node,
                        caption=_shorten_caption(clause),
                        action="highlight",
                        lifecycle="persistent",
                        end_behavior="return_to_normal",
                        edge_id=matched_edge,
                    )
                )

        if cues and timing_track:
            timed_events = resolve_cues_to_events(timing_track, cues, fps=fps)
            steps = [
                ArchStepV2(
                    startFrame=ev.start_frame,
                    endFrame=ev.end_frame,
                    caption=ev.caption,
                    activeNodes=[] if ev.target_id == "overview" else [ev.target_id],
                    activeEdges=[ev.edge_id] if ev.edge_id else [],
                    cameraFocus=ev.target_id,
                )
                for ev in timed_events
            ]
            duration_frames = max(duration_frames, timed_events[-1].end_frame + 1)
        else:
            step_count = max(1, len(scene.beats or []))
            step_len = max(30, duration_frames // step_count)
            steps = []
            for i in range(step_count):
                start_f = i * step_len
                end_f = duration_frames - 1 if i == step_count - 1 else (i + 1) * step_len - 1
                caption = _shorten_caption(scene.beats[i].text) if scene.beats and i < len(scene.beats) else scene.title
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

    # 3. Code / concept scenes with evidence -> ExecutionTracePayload (WordBoundary-synced)
    if ev_refs:
        ev = ev_refs[0]
        code = _extract_code(repo_dir, ev.file_path, ev.start_line, ev.end_line)
        code_lines = code.splitlines()
        total_lines = max(1, len(code_lines))

        clauses = [c.strip() for c in re.split(r"(?<=[.!?;—])\s+", scene.narration_script or "") if len(c.strip()) > 12]
        if timing_track and len(clauses) >= 2:
            code_cues = [
                VisualCue(
                    cue_id=f"code_{i}",
                    spoken_text=cl[:60],
                    target_id=str(i),
                    caption=_shorten_caption(cl),
                    action="highlight",
                    lifecycle="persistent",
                    end_behavior="return_to_normal",
                )
                for i, cl in enumerate(clauses[:8])
            ]
            timed_code = resolve_cues_to_events(timing_track, code_cues, fps=fps)
            duration_frames = max(duration_frames, timed_code[-1].end_frame + 1)
            step_windows = [(ev_t.start_frame, ev_t.end_frame, ev_t.caption) for ev_t in timed_code]
        else:
            beats = scene.beats or []
            step_count = max(1, len(beats))
            step_len = max(30, duration_frames // step_count)
            step_windows = [
                (
                    i * step_len,
                    duration_frames - 1 if i == step_count - 1 else (i + 1) * step_len - 1,
                    _shorten_caption(beats[i].text) if i < len(beats) else scene.title,
                )
                for i in range(step_count)
            ]

        step_count = len(step_windows)
        exec_steps: list[ExecutionStepV2] = []
        for i, (start_f, end_f, caption) in enumerate(step_windows):
            hl_start = min(total_lines, max(1, int(i * total_lines / step_count) + 1))
            hl_end = min(total_lines, hl_start + 3)
            slice_text = "\n".join(code_lines[hl_start - 1 : hl_end])
            facts = _extract_code_facts(slice_text)
            exec_steps.append(
                ExecutionStepV2(
                    startFrame=start_f,
                    endFrame=end_f,
                    highlightLines=list(range(hl_start, hl_end + 1)),
                    caption=caption,
                    focusTarget="code" if i % 2 == 1 else "overview",
                    edgeLabel=f"lines {ev.start_line + hl_start - 1}-{ev.start_line + hl_end - 1}",
                    inputEntries=[
                        StateEntryV2(key="symbol", value=ev.symbol or ev.file_path, status="read"),
                    ],
                    outputEntries=facts or [
                        StateEntryV2(key="focus", value=f"{ev.file_path}:{ev.start_line + hl_start - 1}", status="added")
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
