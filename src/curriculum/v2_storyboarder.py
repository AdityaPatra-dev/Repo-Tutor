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

from src.audio.word_sync import SceneTimingTrack, VisualCue, WordTiming, resolve_cues_to_events, resolve_word_trigger_frame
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
    TerminalDemoPayload,
    TerminalDemoStepV2,
    TimelineSubEventV2,
    validate_direction,
)
from src.curriculum.v2_builders import (
    build_diff_evolution_direction,
    build_magic_code_direction,
    build_memory_state_direction,
    build_sequence_flow_direction,
    build_word_anchored_sub_events,
    select_primitive_for_scene,
)


def _extract_code(repo_dir: Path, file_path: str, start_line: int, end_line: int, max_lines: int = 80, max_cols: int = 76) -> str:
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


def _to_tree_item_v2(it: dict[str, Any], idx: int = 0) -> RepoTreeItemV2:
    allowed_kinds = ("folder", "file", "terminal", "git", "cpu", "module", "server", "api")
    k = it.get("kind", "file")
    return RepoTreeItemV2(
        path=str(it.get("path", "")),
        role=str(it.get("role", "Repository item")),
        kind=k if k in allowed_kinds else "file",
        langTag=it.get("langTag"),
        iconUri=it.get("iconUri"),
        depth=int(it.get("depth", 0)),
        highlight=(idx == 0),
        children=[_to_tree_item_v2(c, c_i) for c_i, c in enumerate((it.get("children") or [])[:6])],
    )


def _shorten_caption(text: str, limit: int = 165) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: limit - 3].rsplit(" ", 1)[0] + "..."


def _build_execution_sub_events(
    start_f: int,
    end_f: int,
    highlight_lines: list[int],
    timing_track: Optional[SceneTimingTrack] = None,
    fps: int = 30,
) -> list[TimelineSubEventV2]:
    """Subdivide multi-line steps (>= 2s) into progressive line highlights anchored to WordTiming."""
    return build_word_anchored_sub_events(
        start_f,
        end_f,
        highlight_lines=highlight_lines,
        timing_track=timing_track,
        fps=fps,
    )


def _build_arch_sub_events(
    start_f: int,
    end_f: int,
    active_nodes: list[str],
    active_edges: list[str],
    timing_track: Optional[SceneTimingTrack] = None,
    fps: int = 30,
) -> list[TimelineSubEventV2]:
    """Subdivide multi-node/edge arch steps (>= 2s) into progressive pulses anchored to WordTiming."""
    return build_word_anchored_sub_events(
        start_f,
        end_f,
        active_nodes=active_nodes,
        active_edges=active_edges,
        timing_track=timing_track,
        fps=fps,
    )


def build_deterministic_direction(
    scene: SceneSpec,
    repo_dir: Path,
    fps: int = 30,
    timing_track: Optional[SceneTimingTrack] = None,
    segment_windows: Optional[list[tuple[int, int]]] = None,
    seg0_words: Optional[list[WordTiming]] = None,
    observed_trace: Any = None,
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

    # -1. Co-designed LLM Storyboard (narration + matched visuals created together)
    codesigned = scene.visual_brief.get("codesigned")
    if isinstance(codesigned, dict) and codesigned.get("segments"):
        segs = codesigned["segments"]
        cues = [
            VisualCue(
                cue_id=f"cs_{i}",
                spoken_text=str(seg.get("spoken_text", ""))[:60],
                target_id=str(i),
                caption=_shorten_caption(str(seg.get("caption") or seg.get("spoken_text") or scene.title)),
                action="highlight",
                lifecycle="persistent",
                end_behavior="return_to_normal",
            )
            for i, seg in enumerate(segs)
        ]
        if segment_windows and len(segment_windows) == len(segs):
            windows = [
                (
                    segment_windows[i][0],
                    segment_windows[i][1],
                    _shorten_caption(str(segs[i].get("caption") or segs[i].get("spoken_text") or scene.title)),
                )
                for i in range(len(segs))
            ]
            duration_frames = max(duration_frames, segment_windows[-1][1] + 1)
        elif timing_track and cues:
            timed = resolve_cues_to_events(timing_track, cues, fps=fps)
            duration_frames = max(duration_frames, timed[-1].end_frame + 1)
            windows = [(ev_t.start_frame, ev_t.end_frame, ev_t.caption) for ev_t in timed]
        else:
            step_len = max(30, duration_frames // max(1, len(segs)))
            windows = [
                (
                    i * step_len,
                    duration_frames - 1 if i == len(segs) - 1 else (i + 1) * step_len - 1,
                    _shorten_caption(str(segs[i].get("caption") or segs[i].get("spoken_text") or scene.title)),
                )
                for i in range(len(segs))
            ]

        if codesigned.get("mode") == "repo_intro":
            raw_items = scene.visual_brief.get("tree_items") or []
            tree_items = [_to_tree_item_v2(it, idx) for idx, it in enumerate(raw_items[:10])]
            setup_cmds = scene.visual_brief.get("setup_commands") or []
            repo_url = scene.visual_brief.get("repo_url")
            display_name = (
                repo_url.rstrip("/").split("/")[-1].replace(".git", "")
                if repo_url
                else (repo_dir.parent.name if repo_dir.name == "repo" else repo_dir.name)
            )
            cli_cmd = setup_cmds[0] if setup_cmds else f"git clone {repo_url}" if repo_url else f"cd {display_name}"
            intro_steps = [
                RepoIntroStepV2(
                    startFrame=windows[i][0],
                    endFrame=windows[i][1],
                    activeIndex=int(segs[i].get("active_index", -1)),
                    caption=windows[i][2],
                )
                for i in range(len(segs))
            ]
            raw_badges = list(scene.visual_brief.get("tech_stack_icons") or [])
            seg0_start = windows[0][0] if windows else 0
            seg0_end = windows[0][1] if windows else min(duration_frames - 1, 180)
            seg0_span = max(30, seg0_end - seg0_start)
            lang_breakdown = list(scene.visual_brief.get("language_breakdown") or [])
            lang_bar_trigger: Optional[int] = None
            if seg0_words and raw_badges:
                seg0_track = SceneTimingTrack(scene_id=scene.scene_id, fps=fps, duration_ms=0, words=seg0_words)
                resolved_badges = []
                for b_idx, b in enumerate(raw_badges):
                    tf = resolve_word_trigger_frame(seg0_track, str(b.get("name", "")))
                    fallback_tf = int(seg0_start + 30 + (b_idx * seg0_span * 0.55) / max(1, len(raw_badges)))
                    resolved_badges.append({
                        "name": b["name"],
                        "iconUri": b.get("iconUri"),
                        "triggerFrame": tf if tf is not None else fallback_tf,
                    })
                for kw in [*(str(l.get("name", "")) for l in lang_breakdown[:2]), "language", "written", "built"]:
                    if kw:
                        ltf = resolve_word_trigger_frame(seg0_track, kw)
                        if ltf is not None:
                            lang_bar_trigger = ltf
                            break
            else:
                resolved_badges = [
                    {
                        "name": b["name"],
                        "iconUri": b.get("iconUri"),
                        "triggerFrame": int(seg0_start + 30 + (b_idx * seg0_span * 0.55) / max(1, len(raw_badges))),
                    }
                    for b_idx, b in enumerate(raw_badges)
                ]
            if lang_bar_trigger is None:
                last_b = max((b["triggerFrame"] for b in resolved_badges), default=seg0_start + 30)
                lang_bar_trigger = min(max(last_b + 24, int(seg0_start + seg0_span * 0.55)), max(0, seg0_end - 15))
            return AnimationDirectionV2(
                sceneId=scene.scene_id,
                primitive="repo_intro",
                title=scene.title,
                subtitle=repo_url or display_name,
                provenance="static_inference",
                durationFrames=duration_frames,
                evidence=ev_refs,
                payload=RepoIntroPayload(
                    repoName=display_name,
                    tagline=scene.learning_objective or scene.title,
                    repoUrl=repo_url,
                    previewImageUrl=_github_opengraph_url(repo_url),
                    techStack=list(scene.visual_brief.get("tech_stack") or []),
                    techStackIcons=resolved_badges,
                    languageBreakdown=lang_breakdown,
                    langBarTriggerFrame=lang_bar_trigger,
                    cliCommand=cli_cmd,
                    caption=windows[0][2],
                    treeItems=tree_items,
                    steps=intro_steps,
                ),
            )

        if codesigned.get("mode") == "arch_flow" and codesigned.get("nodes"):
            nodes = [ArchNodeV2.model_validate(n) for n in codesigned["nodes"]]
            edges = [ArchEdgeV2.model_validate(e) for e in (codesigned.get("edges") or [])]
            arch_steps = [
                ArchStepV2(
                    startFrame=windows[i][0],
                    endFrame=windows[i][1],
                    caption=windows[i][2],
                    activeNodes=[str(n) for n in (segs[i].get("active_nodes") or [])],
                    activeEdges=[str(e) for e in (segs[i].get("active_edges") or [])],
                    cameraFocus=str(segs[i].get("camera_focus") or "overview"),
                    subEvents=_build_arch_sub_events(
                        windows[i][0],
                        windows[i][1],
                        [str(n) for n in (segs[i].get("active_nodes") or [])],
                        [str(e) for e in (segs[i].get("active_edges") or [])],
                        timing_track=timing_track,
                        fps=fps,
                    ),
                )
                for i in range(len(segs))
            ]
            return AnimationDirectionV2(
                sceneId=scene.scene_id,
                primitive="arch_flow",
                title=scene.title,
                subtitle=ev_refs[0].file_path if ev_refs else None,
                provenance="static_inference",
                durationFrames=duration_frames,
                evidence=ev_refs,
                payload=ArchFlowPayload(nodes=nodes, edges=edges, steps=arch_steps),
            )

        if codesigned.get("mode") == "execution_trace" and ev_refs:
            ev = ev_refs[0]
            code = _extract_code(repo_dir, ev.file_path, ev.start_line, ev.end_line)
            exec_steps = []
            for i, seg in enumerate(segs):
                in_entries = [
                    StateEntryV2(
                        key=str(e.get("key", "input"))[:24],
                        value=str(e.get("value", ""))[:36],
                        status=e.get("status", "read") if e.get("status") in ("unchanged", "read", "added", "updated") else "read",
                    )
                    for e in (seg.get("input_entries") or [])[:4]
                ]
                out_entries = [
                    StateEntryV2(
                        key=str(e.get("key", "effect"))[:24],
                        value=str(e.get("value", ""))[:36],
                        status=e.get("status", "added") if e.get("status") in ("unchanged", "read", "added", "updated") else "added",
                    )
                    for e in (seg.get("output_entries") or [])[:4]
                ]
                hl = [int(x) for x in (seg.get("highlight_lines") or [1])]
                exec_steps.append(
                    ExecutionStepV2(
                        startFrame=windows[i][0],
                        endFrame=windows[i][1],
                        highlightLines=hl,
                        caption=windows[i][2],
                        focusTarget=seg.get("focus_target", "overview") if seg.get("focus_target") in ("overview", "code", "state") else "overview",
                        edgeLabel=str(seg.get("edge_label") or f"step {i + 1}")[:22],
                        inputLabel=str(seg.get("input_label") or f"INPUT · {ev.file_path}")[:28],
                        outputLabel=str(seg.get("output_label") or "EFFECT / RETURN")[:28],
                        inputEntries=in_entries or [StateEntryV2(key="file", value=ev.file_path, status="read")],
                        outputEntries=out_entries or [StateEntryV2(key="lines", value=str(seg.get("highlight_lines")), status="added")],
                        subEvents=_build_execution_sub_events(
                            windows[i][0], windows[i][1], hl, timing_track=timing_track, fps=fps
                        ),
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

        if codesigned.get("mode") == "sequence_flow":
            seq_dir = build_sequence_flow_direction(
                scene, repo_dir, ev_refs, windows, duration_frames, codesigned=codesigned
            )
            if seq_dir is not None:
                return seq_dir

        if codesigned.get("mode") == "memory_state":
            mem_dir = build_memory_state_direction(
                scene, ev_refs, windows, duration_frames, codesigned=codesigned, observed_trace=observed_trace
            )
            if mem_dir is not None:
                return mem_dir

        if codesigned.get("mode") == "magic_code":
            code = _extract_code(repo_dir, ev_refs[0].file_path, ev_refs[0].start_line, ev_refs[0].end_line) if ev_refs else ""
            mag_dir = build_magic_code_direction(
                scene, ev_refs, windows, duration_frames, code_slice=code, codesigned=codesigned
            )
            if mag_dir is not None:
                return mag_dir

        if codesigned.get("mode") == "diff_evolution":
            diff_dir = build_diff_evolution_direction(
                scene, ev_refs, windows, duration_frames, codesigned=codesigned
            )
            if diff_dir is not None:
                return diff_dir

    # 0. Whole-Repo Overview & File Tree scene -> RepoIntroPayload with GitHub preview + timed tree walk
    if scene.scene_kind == "overview" and scene.visual_brief.get("tree_items"):
        raw_items = scene.visual_brief.get("tree_items") or []
        tree_items = [_to_tree_item_v2(it, idx) for idx, it in enumerate(raw_items[:10])]
        setup_cmds = scene.visual_brief.get("setup_commands") or []
        repo_url = scene.visual_brief.get("repo_url")
        display_name = (
            repo_url.rstrip("/").split("/")[-1].replace(".git", "")
            if repo_url
            else (repo_dir.parent.name if repo_dir.name == "repo" else repo_dir.name)
        )
        cli_cmd = setup_cmds[0] if setup_cmds else f"git clone {repo_url}" if repo_url else f"cd {display_name}"
        cues = [
            VisualCue(
                cue_id="tree_intro",
                spoken_text="Welcome",
                target_id="-1",
                caption=_shorten_caption(f"{display_name} — {scene.learning_objective or scene.title}"),
                action="reveal",
                lifecycle="persistent",
                end_behavior="persist",
            )
        ] + [
            VisualCue(
                cue_id=f"tree_{idx}",
                spoken_text=item.path.strip("/").split(".")[0].replace("_", " "),
                target_id=str(idx),
                caption=_shorten_caption(f"{item.path} — {item.role}"),
                action="highlight",
                lifecycle="persistent",
                end_behavior="return_to_normal",
            )
            for idx, item in enumerate(tree_items)
            if item.depth == 0
        ]
        if segment_windows and len(segment_windows) == len(segs):
            windows = [
                (
                    segment_windows[i][0],
                    segment_windows[i][1],
                    _shorten_caption(str(segs[i].get("caption") or segs[i].get("spoken_text") or scene.title)),
                )
                for i in range(len(segs))
            ]
            duration_frames = max(duration_frames, segment_windows[-1][1] + 1)
        elif timing_track and cues:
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
        raw_badges = list(scene.visual_brief.get("tech_stack_icons") or [])
        det_badges = [
            {"name": b["name"], "iconUri": b.get("iconUri"), "triggerFrame": 30 + b_idx * 24}
            for b_idx, b in enumerate(raw_badges)
        ]
        det_lang_breakdown = list(scene.visual_brief.get("language_breakdown") or [])
        det_lang_trigger = max(90, (det_badges[-1]["triggerFrame"] + 24) if det_badges else 90)
        return AnimationDirectionV2(
            sceneId=scene.scene_id,
            primitive="repo_intro",
            title=scene.title,
            subtitle=repo_url or repo_dir.name,
            provenance="static_inference",
            durationFrames=duration_frames,
            evidence=ev_refs,
            payload=RepoIntroPayload(
                repoName=display_name,
                tagline=scene.learning_objective or scene.title,
                repoUrl=repo_url,
                previewImageUrl=_github_opengraph_url(repo_url),
                techStack=list(scene.visual_brief.get("tech_stack") or []),
                techStackIcons=det_badges,
                languageBreakdown=det_lang_breakdown,
                langBarTriggerFrame=det_lang_trigger,
                cliCommand=cli_cmd,
                caption=_shorten_caption(scene.narration_script or scene.title),
                treeItems=tree_items,
                steps=intro_steps,
            ),
        )

    # 1. Contribute / CLI Setup scenes -> TerminalDemoPayload with real setup & test commands
    if scene.scene_kind == "contribute":
        setup_cmds = list(scene.visual_brief.get("setup_commands") or [])
        test_cmds = list(scene.visual_brief.get("test_commands") or [])
        cmds: list[tuple[str, list[str], str]] = []
        for c in setup_cmds[:2]:
            cmds.append((c, ["Installing dependencies...", "✓ Setup complete"], f"Run `{c}` to set up the environment."))
        for c in test_cmds[:2]:
            cmds.append((c, ["Running checks...", "✓ All checks passed"], f"Verify changes with `{c}`."))
        if not cmds:
            first_file = ev_refs[0].file_path if ev_refs else "README.md"
            cmds = [
                (f"cd {repo_dir.name}", [f"Entered {repo_dir.name}/"], f"Start in `{repo_dir.name}`."),
                (f"ls -la {first_file}", [f"Inspect {first_file} to get started"], f"Explore `{first_file}` first."),
            ]
        step_len = max(30, duration_frames // max(1, len(cmds)))
        term_steps = [
            TerminalDemoStepV2(
                startFrame=i * step_len,
                endFrame=duration_frames - 1 if i == len(cmds) - 1 else (i + 1) * step_len - 1,
                command=cmd,
                outputLines=out_lines,
                caption=_shorten_caption(cap),
                status="ok",
            )
            for i, (cmd, out_lines, cap) in enumerate(cmds)
        ]
        return AnimationDirectionV2(
            sceneId=scene.scene_id,
            primitive="terminal_demo",
            title=scene.title,
            subtitle=f"{repo_dir.name} · Quickstart",
            provenance="static_inference",
            durationFrames=duration_frames,
            evidence=ev_refs,
            payload=TerminalDemoPayload(shellLabel="$", steps=term_steps),
        )

    # 2. Architecture / data-flow scenes -> SequenceFlowPayload or ArchFlowPayload
    spoken_symbols = _extract_spoken_nodes(scene.narration_script)
    raw_nodes = spoken_symbols if len(spoken_symbols) >= 3 else (scene.visual_brief.get("nodes") or [])
    if scene.scene_kind in ("architecture", "overview", "data_flow") and raw_nodes:
        selected_prim, _, _ = select_primitive_for_scene(scene)
        if selected_prim == "sequence_flow":
            from src.curriculum.v2_builders import _step_windows_for_scene
            seq_windows, seq_dur = _step_windows_for_scene(scene, duration_frames, timing_track=timing_track, fps=fps)
            seq_dir = build_sequence_flow_direction(scene, repo_dir, ev_refs, seq_windows, seq_dur)
            if seq_dir is not None:
                return seq_dir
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
                    subEvents=_build_arch_sub_events(
                        ev.start_frame,
                        ev.end_frame,
                        ([ev.target_id] if ev.target_id != "overview" else [])
                        + [n.id for n in nodes if n.id != ev.target_id][:3],
                        ([ev.edge_id] if ev.edge_id else [])
                        + [e.id for e in edges if e.id != ev.edge_id][:3],
                        timing_track=timing_track,
                        fps=fps,
                    ),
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
                        subEvents=_build_arch_sub_events(
                            start_f,
                            end_f,
                            [focus_node],
                            [edges[min(i, len(edges) - 1)].id] if edges else [],
                            timing_track=timing_track,
                            fps=fps,
                        ),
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
        selected_prim, confidence, _ = select_primitive_for_scene(scene, code)
        if confidence in ("high", "medium"):
            if selected_prim == "diff_evolution":
                diff_dir = build_diff_evolution_direction(scene, ev_refs, step_windows, duration_frames)
                if diff_dir is not None:
                    return diff_dir
            elif selected_prim == "magic_code":
                mag_dir = build_magic_code_direction(scene, ev_refs, step_windows, duration_frames, code_slice=code)
                if mag_dir is not None:
                    return mag_dir
            elif selected_prim == "memory_state":
                mem_dir = build_memory_state_direction(
                    scene, ev_refs, step_windows, duration_frames, code_slice=code, observed_trace=observed_trace
                )
                if mem_dir is not None:
                    return mem_dir
            elif selected_prim == "sequence_flow":
                seq_dir = build_sequence_flow_direction(scene, repo_dir, ev_refs, step_windows, duration_frames, code_slice=code)
                if seq_dir is not None:
                    return seq_dir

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
                    inputLabel=f"INPUT · {ev.file_path}",
                    outputLabel="EXTRACTED SYMBOLS",
                    inputEntries=[
                        StateEntryV2(key="symbol", value=ev.symbol or ev.file_path, status="read"),
                    ],
                    outputEntries=facts or [
                        StateEntryV2(key="focus", value=f"{ev.file_path}:{ev.start_line + hl_start - 1}", status="added")
                    ],
                    subEvents=_build_execution_sub_events(
                        start_f,
                        end_f,
                        list(range(hl_start, hl_end + 1)),
                        timing_track=timing_track,
                        fps=fps,
                    ),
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


def _extract_json_block(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if "```" in cleaned:
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


async def codesign_scene_async(
    scene: SceneSpec,
    repo_dir: Path,
    kb: Any = None,
) -> SceneSpec:
    """
    Co-design narration + matched visual segments for a single scene in one LLM call,
    grounded in actual repo code and CodeGraph entities. Falls back cleanly on error.
    """
    if scene.scene_kind == "overview" and scene.visual_brief.get("tree_items"):
        from src.llm.client import simple_prompt

        tree_items = scene.visual_brief["tree_items"]
        readme_path = repo_dir / "README.md"
        readme_excerpt = (
            readme_path.read_text(encoding="utf-8", errors="replace")[:1400]
            if readme_path.is_file()
            else ""
        )
        indexed_lines = []
        for i, it in enumerate(tree_items):
            indexed_lines.append(f"[{i}] {it['path']} ({it['role']})")
            for ch in (it.get("children") or []):
                indexed_lines.append(f"     └─ {ch['path']} ({ch['role']})")
        indexed_items = "\n".join(indexed_lines)
        root_indices = list(range(len(tree_items)))
        prompt = (
            f"Repository: {getattr(kb, 'project_name', repo_dir.name)}\n"
            f"Languages & Tech Stack: {', '.join(getattr(kb, 'tech_stack', []) or [])}\n"
            f"README Excerpt:\n{readme_excerpt}\n\n"
            f"Repository Tree Items:\n{indexed_items}\n\n"
            "Write a warm, natural, human-sounding spoken walkthrough of this repository as JSON.\n"
            "Rules:\n"
            "- Segment 0 (active_index: -1) MUST introduce what the repo does AND explicitly name the languages/tech stack used.\n"
            f"- Cover EVERY top-level item (indices {root_indices}) in order without skipping any! For folders, mention the key files shown indented underneath.\n"
            "- Speak project/file names naturally for TTS (say 'Youtube Download', never say 'underscore'; say 'app dot py' or 'download playlist dot py', NEVER repeat robotic labels like '(main entry point)').\n"
            'JSON format: {"segments": [{"spoken_text": "...", "active_index": -1, "caption": "short <=140 chars"}]}\n'
            "Return ONLY valid JSON."
        )
        try:
            raw = await simple_prompt(prompt, temperature=0.4)
            data = _extract_json_block(raw)
            segs = data.get("segments") or []
            valid_segs = [
                {
                    "spoken_text": str(s["spoken_text"]).strip(),
                    "active_index": max(-1, min(len(tree_items) - 1, int(s.get("active_index", -1)))),
                    "caption": _shorten_caption(str(s.get("caption") or s["spoken_text"])),
                }
                for s in segs
                if s.get("spoken_text")
            ]
            if len(valid_segs) >= 3:
                scene.narration_script = " ".join(s["spoken_text"] for s in valid_segs)
                scene.visual_brief["codesigned"] = {
                    "mode": "repo_intro",
                    "segments": valid_segs,
                }
        except Exception:
            pass
        return scene

    if scene.scene_kind == "contribute" or not scene.evidence:
        return scene

    from src.llm.client import simple_prompt

    ev = scene.evidence[0]
    code = _extract_code(repo_dir, ev.file_path, ev.start_line, ev.end_line)
    numbered = "\n".join(f"{i + 1:02d}: {ln}" for i, ln in enumerate(code.splitlines()))
    total_lines = max(1, len(code.splitlines()))

    target_prim, _, _ = select_primitive_for_scene(scene, code, kb)

    if scene.scene_kind in ("architecture", "overview", "data_flow") and target_prim != "sequence_flow":
        symbols = [s.name for s in (getattr(kb, "top_symbols", None) or [])[:8]]
        edges = getattr(kb, "graph_edges", None) or []
        prompt = (
            f"Project: {getattr(kb, 'project_name', repo_dir.name)}\n"
            f"Scene: {scene.title}\n"
            f"Entry Evidence ({ev.file_path}:{ev.start_line}-{ev.end_line}):\n{numbered}\n"
            f"Known Symbols: {symbols}\n"
            f"Known Edges: {edges[:10]}\n\n"
            "Co-design an architecture explanation as JSON:\n"
            '{\n'
            '  "nodes": [{"id": "n0", "label": "ShortName", "subtitle": "file.py or role", "kind": "module|terminal|git|cpu|file|transform|queue"}],\n'
            '  "edges": [{"id": "e0", "source": "n0", "target": "n1", "label": "data"}],\n'
            '  "segments": [{"spoken_text": "1-2 crisp sentences", "active_nodes": ["n0"], "active_edges": ["e0"], "camera_focus": "overview or node id", "caption": "short <=150 chars"}]\n'
            '}\n'
            "Rules: 3-6 nodes, 4-6 segments, every node mentioned in spoken_text MUST exist in nodes[]. Return ONLY valid JSON."
        )
        try:
            raw = await simple_prompt(prompt, temperature=0.3)
            data = _extract_json_block(raw)
            nodes = [ArchNodeV2.model_validate(n) for n in (data.get("nodes") or [])[:8]]
            if len(nodes) < 2 or not (data.get("segments")):
                return scene
            node_ids = {n.id for n in nodes}
            edges_v2 = [
                ArchEdgeV2.model_validate(e)
                for e in (data.get("edges") or [])
                if e.get("source") in node_ids and e.get("target") in node_ids and e.get("source") != e.get("target")
            ]
            segments = data["segments"][:8]
            narration = " ".join(str(s["spoken_text"]).strip() for s in segments if s.get("spoken_text"))
            if len(narration) > 30:
                scene.narration_script = narration
                scene.visual_brief["codesigned"] = {
                    "mode": "arch_flow",
                    "nodes": [n.model_dump() for n in nodes],
                    "edges": [e.model_dump() for e in edges_v2],
                    "segments": segments,
                }
        except Exception:
            return scene
        return scene

    if target_prim == "sequence_flow":
        prompt = (
            f"Project: {getattr(kb, 'project_name', repo_dir.name)}\n"
            f"File: {ev.file_path} (snippet lines 1-{total_lines}):\n{numbered}\n\n"
            "Co-design a sequence diagram explanation as JSON:\n"
            '{\n'
            '  "actors": [{"id": "a0", "label": "Caller", "kind": "file"}],\n'
            '  "segments": [{"spoken_text": "1-2 sentences", "from": "a0", "to": "a1", "label": "call()", "kind": "request|response|async", "caption": "short <=150 chars"}]\n'
            '}\n'
            "Rules: 2-5 actors, 3-6 segments, every from/to MUST exist in actors[]. Return ONLY valid JSON."
        )
        try:
            raw = await simple_prompt(prompt, temperature=0.3)
            data = _extract_json_block(raw)
            actors = data.get("actors") or []
            segs = data.get("segments") or []
            if len(actors) >= 2 and len(segs) >= 2:
                narration = " ".join(str(s["spoken_text"]).strip() for s in segs if s.get("spoken_text"))
                if len(narration) > 20:
                    scene.narration_script = narration
                    scene.visual_brief["codesigned"] = {"mode": "sequence_flow", "actors": actors[:6], "segments": segs[:8]}
                    return scene
        except Exception:
            pass
        return scene

    if target_prim == "memory_state":
        prompt = (
            f"Project: {getattr(kb, 'project_name', repo_dir.name)}\n"
            f"File: {ev.file_path} (snippet lines 1-{total_lines}):\n{numbered}\n\n"
            "Co-design a memory/state mutation walkthrough as JSON:\n"
            '{\n'
            '  "segments": [\n'
            '    {"spoken_text": "1-2 sentences", "stack_vars": [{"name": "x", "inlineValue": "1", "refId": "obj0"}], "heap_objects": [{"id": "obj0", "typeLabel": "list", "entries": [{"key": "0", "value": "val", "changed": true}]}], "caption": "short <=150 chars"}\n'
            '  ]\n'
            '}\n'
            "Rules: 3-5 segments showing real variable/collection mutations from the snippet. Return ONLY valid JSON."
        )
        try:
            raw = await simple_prompt(prompt, temperature=0.3)
            data = _extract_json_block(raw)
            segs = [s for s in (data.get("segments") or [])[:6] if s.get("spoken_text")]
            if len(segs) >= 2:
                scene.narration_script = " ".join(str(s["spoken_text"]).strip() for s in segs)
                scene.visual_brief["codesigned"] = {"mode": "memory_state", "segments": segs}
                return scene
        except Exception:
            pass
        return scene

    # code_walkthrough co-design (execution_trace)
    prompt = (
        f"Project: {getattr(kb, 'project_name', repo_dir.name)}\n"
        f"File: {ev.file_path} (snippet lines 1-{total_lines}):\n{numbered}\n\n"
        "Co-design a deep code walkthrough as JSON. Every segment pairs what is spoken with what is highlighted and shown on the right-hand state cards:\n"
        '{\n'
        '  "segments": [\n'
        '    {\n'
        '      "spoken_text": "1-2 crisp sentences explaining logic, inputs, edge cases, or return values",\n'
        '      "highlight_lines": [1, 2, 3],\n'
        '      "focus_target": "overview|code|state",\n'
        '      "input_label": "INPUT · <actual param/context name>",\n'
        '      "output_label": "EFFECT · <actual result/return name>",\n'
        '      "edge_label": "short action <=18 chars",\n'
        '      "input_entries": [{"key": "param", "value": "meaning/type", "status": "read"}],\n'
        '      "output_entries": [{"key": "var", "value": "result", "status": "added"}],\n'
        '      "caption": "short <=150 chars"\n'
        '    }\n'
        '  ]\n'
        '}\n'
        f"Rules: 4-6 segments, highlight_lines MUST be integers in 1..{total_lines}. Return ONLY valid JSON."
    )
    try:
        raw = await simple_prompt(prompt, temperature=0.3)
        data = _extract_json_block(raw)
        segments = data.get("segments") or []
        valid_segs = []
        for seg in segments[:8]:
            hl = [int(x) for x in (seg.get("highlight_lines") or []) if 1 <= int(x) <= total_lines]
            if not hl:
                hl = [1]
            if seg.get("spoken_text"):
                seg["highlight_lines"] = hl
                valid_segs.append(seg)
        if len(valid_segs) >= 2:
            scene.narration_script = " ".join(str(s["spoken_text"]).strip() for s in valid_segs)
            scene.visual_brief["codesigned"] = {
                "mode": "execution_trace",
                "segments": valid_segs,
            }
    except Exception:
        return scene
    return scene
