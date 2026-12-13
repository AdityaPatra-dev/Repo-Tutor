"""
Repo-Tutor V2 Per-Primitive Builders & Deterministic Scene Router
-----------------------------------------------------------------
Builds validated AnimationDirectionV2 payloads for the 4 previously-unused
Remotion primitives (sequence_flow, memory_state, magic_code, diff_evolution),
routes scenes deterministically from AST/CodeGraph signals with confidence-scored
fallback, and anchors subEvents to WordTiming boundaries.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Any, Literal, Optional

from src.audio.word_sync import SceneTimingTrack
from src.config import SceneSpec
from src.curriculum.v2_schema import (
    AnimationDirectionV2,
    CodeCalloutV2,
    DiffEvolutionPayload,
    DiffEvolutionStepV2,
    EvidenceRefV2,
    HeapEntryV2,
    HeapObjectV2,
    MagicCodePayload,
    MagicCodeStepV2,
    MemoryStatePayload,
    MemoryStepV2,
    SequenceActorV2,
    SequenceFlowPayload,
    SequenceMessageV2,
    StackFrameVarV2,
    TimelineSubEventV2,
)

ConfidenceLevel = Literal["high", "medium", "low"]


def _shorten(text: str, limit: int = 165) -> str:
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    return text[: limit - 3].rsplit(" ", 1)[0] + "..."


def build_word_anchored_sub_events(
    start_f: int,
    end_f: int,
    highlight_lines: Optional[list[int]] = None,
    active_nodes: Optional[list[str]] = None,
    active_edges: Optional[list[str]] = None,
    timing_track: Optional[SceneTimingTrack] = None,
    fps: int = 30,
) -> list[TimelineSubEventV2]:
    """
    Subdivide a step >= 2s (60 frames) into ~1.5s progressive sub-events.
    When `timing_track` has WordTiming entries inside [start_f, end_f],
    boundaries snap to spoken word start frames so visual transitions align
    with natural speech cadence.
    """
    span = end_f - start_f + 1
    hl = highlight_lines or []
    nodes = active_nodes or []
    edges = active_edges or []
    item_count = max(len(hl), len(nodes), len(edges))
    if span < 60 or item_count < 2:
        return []

    target_count = min(item_count, max(2, span // max(36, int(1.5 * fps))))

    # Try anchoring split points to WordTiming boundaries inside [start_f, end_f]
    split_frames: list[int] = [start_f]
    if timing_track and timing_track.words:
        min_gap = max(24, int(1.0 * fps))
        candidate_frames = sorted(
            {
                w.start_frame
                for w in timing_track.words
                if w.start_frame is not None and start_f + min_gap <= w.start_frame <= end_f - min_gap
            }
        )
        if len(candidate_frames) >= target_count - 1:
            # Pick evenly spaced word boundaries from candidates
            for k in range(1, target_count):
                ideal = start_f + (k * span) // target_count
                best = min(candidate_frames, key=lambda f: abs(f - ideal))
                if best > split_frames[-1] + 15 and best < end_f - 15:
                    split_frames.append(best)

    if len(split_frames) < target_count:
        sub_len = span // target_count
        split_frames = [start_f + idx * sub_len for idx in range(target_count)]

    actual_count = len(split_frames)
    subs: list[TimelineSubEventV2] = []
    for idx in range(actual_count):
        s = split_frames[idx]
        e = end_f if idx == actual_count - 1 else (split_frames[idx + 1] - 1)
        if e < s:
            e = s
        lo = (idx * len(hl)) // actual_count if hl else 0
        hi = ((idx + 1) * len(hl)) // actual_count if hl else 0
        hl_chunk = hl[lo:max(lo + 1, hi)] if hl else []
        n_slice = [nodes[idx % len(nodes)]] if nodes else []
        e_slice = [edges[idx % len(edges)]] if edges else []
        subs.append(
            TimelineSubEventV2(
                startFrame=s,
                endFrame=e,
                highlightLines=hl_chunk,
                activeNodes=n_slice,
                activeEdges=e_slice,
            )
        )
    return subs


def _analyze_code_signals(code_slice: str) -> dict[str, Any]:
    """Extract lightweight AST/regex structural signals from a code snippet."""
    signals: dict[str, Any] = {
        "has_loop": False,
        "mutation_count": 0,
        "assign_count": 0,
        "call_targets": [],
        "async_count": 0,
        "func_defs": [],
        "var_names": [],
    }
    if not code_slice.strip():
        return signals

    # Regex fallback works for TS/JS/Go/Rust/Python even if snippet is partial
    async_hits = re.findall(r"\b(?:await|async|fetch|requests\.|httpx\.|emit|publish|enqueue|dispatch)\b", code_slice)
    signals["async_count"] = len(async_hits)
    if re.search(r"\b(?:for|while)\b", code_slice):
        signals["has_loop"] = True

    mut_hits = re.findall(r"\.(?:append|pop|extend|update|set|add|delete|push|splice|insert)\s*\(|\[[^\]]+\]\s*=", code_slice)
    signals["mutation_count"] = len(mut_hits)

    # Try Python AST for accurate call targets & assignments when valid Python
    try:
        tree = ast.parse(code_slice)
        calls: list[str] = []
        vars_seen: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                signals["func_defs"].append(node.name)
            elif isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
                signals["has_loop"] = True
            elif isinstance(node, (ast.Assign, ast.AugAssign)):
                signals["assign_count"] += 1
                if isinstance(node, ast.Assign):
                    for t in node.targets:
                        if isinstance(t, ast.Name) and t.id not in vars_seen:
                            vars_seen.append(t.id)
                elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
                    if node.target.id not in vars_seen:
                        vars_seen.append(node.target.id)
                    signals["mutation_count"] += 1
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
                    target = f"{node.func.value.id}.{node.func.attr}"
                    if target not in calls:
                        calls.append(target)
                elif isinstance(node.func, ast.Name):
                    if node.func.id not in calls:
                        calls.append(node.func.id)
        signals["call_targets"] = calls[:8]
        signals["var_names"] = vars_seen[:8]
        return signals
    except SyntaxError:
        pass

    # Regex fallback for non-Python or partial slices
    calls_re = re.findall(r"\b([A-Za-z_]\w*\.[A-Za-z_]\w*)\s*\(", code_slice)
    signals["call_targets"] = list(dict.fromkeys(calls_re))[:8]
    assigns_re = re.findall(r"^\s*(?:const|let|var)?\s*([A-Za-z_]\w*)\s*=", code_slice, flags=re.MULTILINE)
    signals["assign_count"] = len(assigns_re)
    signals["var_names"] = list(dict.fromkeys(assigns_re))[:8]
    return signals


def select_primitive_for_scene(
    scene: SceneSpec,
    code_slice: str = "",
    kb: Any = None,
) -> tuple[str, ConfidenceLevel, str]:
    """
    Deterministically select the best V2 Remotion primitive for a SceneSpec
    from explicit hints, scene_kind, and AST/CodeGraph signals.
    Returns (primitive_name, confidence, reason).
    """
    codesigned = scene.visual_brief.get("codesigned")
    if isinstance(codesigned, dict) and codesigned.get("mode"):
        return str(codesigned["mode"]), "high", "codesigned mode"

    explicit = scene.visual_brief.get("primitive") or scene.visual_brief.get("mode")
    valid_primitives = {
        "repo_intro", "arch_flow", "magic_code", "execution_trace",
        "sequence_flow", "memory_state", "terminal_demo", "diff_evolution",
    }
    if explicit in valid_primitives:
        return str(explicit), "high", "explicit visual_brief hint"

    if scene.scene_kind == "overview" and scene.visual_brief.get("tree_items"):
        return "repo_intro", "high", "overview with tree_items"
    if scene.scene_kind == "contribute":
        return "terminal_demo", "high", "contribute finale"

    if scene.scene_kind == "data_flow":
        nodes = scene.visual_brief.get("nodes") or []
        edges = scene.visual_brief.get("edges") or []
        if scene.visual_brief.get("diagram_type") == "feature_journey" and len(nodes) >= 2 and len(edges) >= 1:
            return "sequence_flow", "high", "cross-file feature journey"
        return "arch_flow", "high", "data_flow topology"

    if scene.scene_kind in ("architecture", "overview"):
        return "arch_flow", "high", f"{scene.scene_kind} topology"

    # Code walkthrough / concept scenes: inspect visual_brief & code signals
    if scene.visual_brief.get("before_code") and scene.visual_brief.get("after_code"):
        return "diff_evolution", "high", "before/after code provided"
    if scene.visual_brief.get("code_steps"):
        return "magic_code", "high", "progressive code_steps provided"

    signals = _analyze_code_signals(code_slice)
    title_obj = f"{scene.title} {scene.learning_objective}".lower()

    # 1. Sequence flow for async / API / multi-component call chains
    if (signals["async_count"] >= 2 and len(signals["call_targets"]) >= 2) or (
        len(signals["call_targets"]) >= 3
        and any(kw in title_obj for kw in ("flow", "request", "async", "pipeline", "api", "dispatch", "handler", "journey"))
    ):
        conf: ConfidenceLevel = "high" if signals["async_count"] >= 2 else "medium"
        return "sequence_flow", conf, f"multi-target calls ({len(signals['call_targets'])})"

    # 2. Memory state for loops, collections, caches, and state mutations
    if (signals["has_loop"] and signals["mutation_count"] >= 1 and signals["assign_count"] >= 2) or (
        signals["mutation_count"] >= 2 and len(signals["var_names"]) >= 2
    ) or any(kw in title_obj for kw in ("state", "cache", "queue", "stack", "memory", "buffer", "dp", "graph")):
        if len(signals["var_names"]) >= 2 or signals["mutation_count"] >= 2:
            return "memory_state", "high", "loop/state mutations detected"

    # 3. Magic code for multi-function / builder / refactor / decorator patterns
    if len(signals["func_defs"]) >= 2 and any(
        kw in title_obj for kw in ("build", "refactor", "transform", "compose", "construct", "step")
    ):
        return "magic_code", "medium", "multi-stage code construction"

    return "execution_trace", "high", "default line-by-line walkthrough"


def _step_windows_for_scene(
    scene: SceneSpec,
    duration_frames: int,
    timing_track: Optional[SceneTimingTrack] = None,
    segment_windows: Optional[list[tuple[int, int]]] = None,
    codesigned_segs: Optional[list[dict[str, Any]]] = None,
    fps: int = 30,
) -> tuple[list[tuple[int, int, str]], int]:
    """Compute (startFrame, endFrame, caption) windows and updated durationFrames."""
    if codesigned_segs:
        if segment_windows and len(segment_windows) == len(codesigned_segs):
            windows = [
                (
                    segment_windows[i][0],
                    segment_windows[i][1],
                    _shorten(str(codesigned_segs[i].get("caption") or codesigned_segs[i].get("spoken_text") or scene.title)),
                )
                for i in range(len(codesigned_segs))
            ]
            return windows, max(duration_frames, segment_windows[-1][1] + 1)

        step_len = max(30, duration_frames // max(1, len(codesigned_segs)))
        windows = [
            (
                i * step_len,
                duration_frames - 1 if i == len(codesigned_segs) - 1 else (i + 1) * step_len - 1,
                _shorten(str(codesigned_segs[i].get("caption") or codesigned_segs[i].get("spoken_text") or scene.title)),
            )
            for i in range(len(codesigned_segs))
        ]
        return windows, duration_frames

    beats = scene.beats or []
    clauses = [c.strip() for c in re.split(r"(?<=[.!?;—])\s+", scene.narration_script or "") if len(c.strip()) > 12]
    count = max(2, min(6, len(beats) or len(clauses) or 3))
    step_len = max(30, duration_frames // count)
    windows = []
    for i in range(count):
        s = i * step_len
        e = duration_frames - 1 if i == count - 1 else (i + 1) * step_len - 1
        cap = (
            _shorten(beats[i].text)
            if i < len(beats)
            else (_shorten(clauses[i]) if i < len(clauses) else scene.title)
        )
        windows.append((s, e, cap))
    return windows, duration_frames


_ALLOWED_ASSET_KINDS = {
    "server", "database", "queue", "file", "terminal",
    "folder", "git", "api", "cpu", "transform", "module",
}


def build_sequence_flow_direction(
    scene: SceneSpec,
    repo_dir: Path,
    ev_refs: list[EvidenceRefV2],
    windows: list[tuple[int, int, str]],
    duration_frames: int,
    code_slice: str = "",
    codesigned: Optional[dict[str, Any]] = None,
) -> Optional[AnimationDirectionV2]:
    """Build a SequenceFlowPayload from codesigned data, graph edges, or AST calls."""
    actors: list[SequenceActorV2] = []
    messages: list[SequenceMessageV2] = []

    if codesigned and codesigned.get("actors") and codesigned.get("segments"):
        for idx, a in enumerate((codesigned.get("actors") or [])[:6]):
            raw_kind = str(a.get("kind") or "module").lower()
            safe_kind = raw_kind if raw_kind in _ALLOWED_ASSET_KINDS else "module"
            actors.append(
                SequenceActorV2(
                    id=str(a.get("id") or f"a{idx}"),
                    label=str(a.get("label") or f"Actor {idx}"),
                    subtitle=a.get("subtitle"),
                    kind=safe_kind,  # type: ignore[arg-type]
                )
            )
        actor_ids = {a.id for a in actors}
        segs = codesigned.get("segments") or []
        for idx, seg in enumerate(segs[:len(windows)]):
            frm = str(seg.get("from") or (actors[0].id if actors else "a0"))
            to = str(seg.get("to") or (actors[min(1, len(actors) - 1)].id if actors else "a1"))
            if frm not in actor_ids:
                frm = actors[0].id
            if to not in actor_ids or to == frm:
                to = next((a.id for a in actors if a.id != frm), frm)
            s, e, cap = windows[idx]
            kind = seg.get("kind", "request")
            if kind not in ("request", "response", "async"):
                kind = "request"
            messages.append(
                SequenceMessageV2(
                    id=f"m{idx}",
                    **{"from": frm},
                    to=to,
                    label=_shorten(str(seg.get("label") or f"step {idx + 1}"), 28),
                    kind=kind,
                    startFrame=s,
                    durationFrames=max(18, min(36, e - s + 1)),
                    caption=cap,
                )
            )
    else:
        raw_nodes = list(scene.visual_brief.get("nodes") or [])
        raw_edges = list(scene.visual_brief.get("edges") or [])
        if len(raw_nodes) >= 2:
            for idx, n in enumerate(raw_nodes[:5]):
                label = Path(str(n)).name if "/" in str(n) else str(n)
                actors.append(
                    SequenceActorV2(
                        id=f"a{idx}",
                        label=label[:24],
                        subtitle=str(n)[:32] if label != str(n) else None,
                        kind="file" if "." in label else "module",
                    )
                )
            id_by_name = {str(raw_nodes[i]): f"a{i}" for i in range(min(5, len(raw_nodes)))}
            for idx, (s_f, e_f, cap) in enumerate(windows):
                if idx < len(raw_edges):
                    edge = raw_edges[idx]
                    src_id = id_by_name.get(str(edge[0]), "a0")
                    dst_id = id_by_name.get(str(edge[1]), actors[min(1, len(actors) - 1)].id)
                    lbl = str(edge[2]) if len(edge) > 2 else "calls"
                else:
                    src_id = actors[idx % len(actors)].id
                    dst_id = actors[(idx + 1) % len(actors)].id
                    lbl = f"step {idx + 1}"
                messages.append(
                    SequenceMessageV2(
                        id=f"m{idx}",
                        **{"from": src_id},
                        to=dst_id,
                        label=_shorten(lbl, 28),
                        kind="response" if idx == len(windows) - 1 else "request",
                        startFrame=s_f,
                        durationFrames=max(18, min(36, e_f - s_f + 1)),
                        caption=cap,
                    )
                )
        else:
            signals = _analyze_code_signals(code_slice)
            targets = signals["call_targets"]
            if len(targets) < 2:
                return None
            caller = Path(ev_refs[0].file_path).name if ev_refs else "caller"
            actors.append(SequenceActorV2(id="a0", label=caller[:22], kind="file"))
            seen_t: list[str] = []
            for t in targets[:4]:
                base = t.split(".")[0]
                if base not in seen_t and base != caller:
                    seen_t.append(base)
                    actors.append(SequenceActorV2(id=f"a{len(actors)}", label=base[:22], kind="module"))
            if len(actors) < 2:
                return None
            for idx, (s_f, e_f, cap) in enumerate(windows):
                target_label = targets[idx % len(targets)]
                base = target_label.split(".")[0]
                dst = next((a.id for a in actors if a.label == base[:22]), actors[1].id)
                is_async = "await" in code_slice or "async" in target_label
                messages.append(
                    SequenceMessageV2(
                        id=f"m{idx}",
                        **{"from": "a0" if idx % 2 == 0 else dst},
                        to=dst if idx % 2 == 0 else "a0",
                        label=_shorten(target_label, 28),
                        kind="async" if is_async else ("response" if idx % 2 == 1 else "request"),
                        startFrame=s_f,
                        durationFrames=max(18, min(36, e_f - s_f + 1)),
                        caption=cap,
                    )
                )

    if len(actors) < 2 or not messages:
        return None

    return AnimationDirectionV2(
        sceneId=scene.scene_id,
        primitive="sequence_flow",
        title=scene.title,
        subtitle=ev_refs[0].file_path if ev_refs else None,
        provenance="static_inference",
        durationFrames=duration_frames,
        evidence=ev_refs,
        payload=SequenceFlowPayload(actors=actors, messages=messages),
    )


def should_use_manim(scene: SceneSpec, code_slice: str = "") -> bool:
    """Return True for conceptual/math/algorithm scenes when hybrid Manim is enabled."""
    if scene.renderer == "manim" or scene.visual_brief.get("use_manim"):
        return True
    text = f"{scene.title} {scene.learning_objective}".lower()
    math_keywords = ("matrix", "gradient", "backprop", "eigen", "integral", "fourier", "convex", "vector", "theorem", "proof")
    return any(kw in text for kw in math_keywords)


def build_memory_state_direction(
    scene: SceneSpec,
    ev_refs: list[EvidenceRefV2],
    windows: list[tuple[int, int, str]],
    duration_frames: int,
    code_slice: str = "",
    codesigned: Optional[dict[str, Any]] = None,
    observed_trace: Any = None,
) -> Optional[AnimationDirectionV2]:
    """Build a MemoryStatePayload showing stack variables and heap object mutations."""
    steps: list[MemoryStepV2] = []
    provenance: Literal["static_inference", "observed"] = "static_inference"

    # Prefer verified observed runtime trace events when available
    if observed_trace is not None and getattr(observed_trace, "events", None):
        ev_file = ev_refs[0].file_path if ev_refs else ""
        matching = [
            e for e in observed_trace.events
            if (not ev_file or Path(e.file_path).name == Path(ev_file).name) and e.locals_diff
        ]
        if matching:
            provenance = "observed"
            prev_vals: dict[str, str] = {}
            for idx, (s_f, e_f, cap) in enumerate(windows):
                ev_item = matching[min(idx, len(matching) - 1)]
                items = list(ev_item.locals_diff.items())[:5]
                stack_vars = [
                    StackFrameVarV2(
                        name=str(k)[:20],
                        refId="runtime_locals" if i == 0 else None,
                        inlineValue=str(v)[:28] if i > 0 else None,
                    )
                    for i, (k, v) in enumerate(items)
                ]
                entries = [
                    HeapEntryV2(
                        key=str(k)[:20],
                        value=str(v)[:32],
                        changed=(str(k) in prev_vals and prev_vals[str(k)] != str(v)),
                    )
                    for k, v in items
                ]
                if ev_item.return_repr is not None:
                    entries.append(HeapEntryV2(key="return", value=str(ev_item.return_repr)[:32], changed=True))
                prev_vals = {str(k): str(v) for k, v in items}
                steps.append(
                    MemoryStepV2(
                        startFrame=s_f,
                        endFrame=e_f,
                        caption=cap,
                        stackVars=stack_vars,
                        heapObjects=[HeapObjectV2(id="runtime_locals", typeLabel=f"{ev_item.func_name}()", entries=entries)],
                    )
                )

    if not steps and codesigned and codesigned.get("segments"):
        segs = codesigned["segments"]
        for idx, (s_f, e_f, cap) in enumerate(windows):
            seg = segs[min(idx, len(segs) - 1)]
            stack_vars = [
                StackFrameVarV2(
                    name=str(v.get("name", f"var_{i}")),
                    refId=v.get("refId"),
                    inlineValue=str(v.get("inlineValue")) if v.get("inlineValue") is not None else None,
                )
                for i, v in enumerate((seg.get("stack_vars") or [])[:6])
            ]
            heap_objs = [
                HeapObjectV2(
                    id=str(h.get("id", f"obj_{i}")),
                    typeLabel=str(h.get("typeLabel", "dict")),
                    entries=[
                        HeapEntryV2(
                            key=str(ent.get("key", "k")),
                            value=str(ent.get("value", "")),
                            changed=bool(ent.get("changed", False)),
                        )
                        for ent in (h.get("entries") or [])[:5]
                    ],
                )
                for i, h in enumerate((seg.get("heap_objects") or [])[:3])
            ]
            steps.append(
                MemoryStepV2(
                    startFrame=s_f,
                    endFrame=e_f,
                    caption=cap,
                    stackVars=stack_vars,
                    heapObjects=heap_objs,
                )
            )
    else:
        signals = _analyze_code_signals(code_slice)
        var_names = signals["var_names"]
        if len(var_names) < 1:
            return None
        heap_id = "state_obj"
        for idx, (s_f, e_f, cap) in enumerate(windows):
            stack_vars = [
                StackFrameVarV2(
                    name=vn,
                    refId=heap_id if v_i == 0 else None,
                    inlineValue=f"step_{idx + 1}" if v_i > 0 else None,
                )
                for v_i, vn in enumerate(var_names[:4])
            ]
            entries = [
                HeapEntryV2(
                    key=vn,
                    value="updated" if (v_i == idx % len(var_names)) else "active",
                    changed=(v_i == idx % len(var_names)),
                )
                for v_i, vn in enumerate(var_names[:4])
            ]
            steps.append(
                MemoryStepV2(
                    startFrame=s_f,
                    endFrame=e_f,
                    caption=cap,
                    stackVars=stack_vars,
                    heapObjects=[HeapObjectV2(id=heap_id, typeLabel="locals", entries=entries)],
                )
            )

    if not steps:
        return None

    return AnimationDirectionV2(
        sceneId=scene.scene_id,
        primitive="memory_state",
        title=scene.title,
        subtitle=ev_refs[0].file_path if ev_refs else None,
        provenance=provenance,
        durationFrames=duration_frames,
        evidence=ev_refs,
        payload=MemoryStatePayload(steps=steps),
    )


def build_magic_code_direction(
    scene: SceneSpec,
    ev_refs: list[EvidenceRefV2],
    windows: list[tuple[int, int, str]],
    duration_frames: int,
    code_slice: str = "",
    codesigned: Optional[dict[str, Any]] = None,
) -> Optional[AnimationDirectionV2]:
    """Build a MagicCodePayload for progressive step-by-step code morphing."""
    file_path = ev_refs[0].file_path if ev_refs else "module.py"
    lang = "python" if file_path.endswith(".py") else "typescript"
    steps: list[MagicCodeStepV2] = []

    if codesigned and codesigned.get("segments"):
        segs = codesigned["segments"]
        for idx, (s_f, e_f, cap) in enumerate(windows):
            seg = segs[min(idx, len(segs) - 1)]
            step_code = str(seg.get("code") or code_slice)
            hl = [int(x) for x in (seg.get("highlight_lines") or [1]) if int(x) >= 1]
            callout_raw = seg.get("callout")
            callout = (
                CodeCalloutV2(line=max(1, int(callout_raw.get("line", 1))), label=str(callout_raw.get("label", "")))
                if isinstance(callout_raw, dict) and callout_raw.get("label")
                else None
            )
            steps.append(
                MagicCodeStepV2(
                    startFrame=s_f,
                    endFrame=e_f,
                    code=step_code,
                    highlightLines=hl,
                    caption=cap,
                    callout=callout,
                )
            )
    else:
        lines = code_slice.splitlines()
        if len(lines) < 4:
            return None
        n = len(windows)
        for idx, (s_f, e_f, cap) in enumerate(windows):
            end_line = max(2, min(len(lines), ((idx + 1) * len(lines)) // n))
            prev_end = max(1, (idx * len(lines)) // n)
            partial_code = "\n".join(lines[:end_line])
            hl = list(range(prev_end, end_line + 1))[:6]
            steps.append(
                MagicCodeStepV2(
                    startFrame=s_f,
                    endFrame=e_f,
                    code=partial_code,
                    highlightLines=hl,
                    caption=cap,
                    callout=CodeCalloutV2(line=hl[0], label=_shorten(cap, 36)),
                )
            )

    if not steps:
        return None

    return AnimationDirectionV2(
        sceneId=scene.scene_id,
        primitive="magic_code",
        title=scene.title,
        subtitle=file_path,
        provenance="static_inference",
        durationFrames=duration_frames,
        evidence=ev_refs,
        payload=MagicCodePayload(filePath=file_path, language=lang, steps=steps),
    )


def build_diff_evolution_direction(
    scene: SceneSpec,
    ev_refs: list[EvidenceRefV2],
    windows: list[tuple[int, int, str]],
    duration_frames: int,
    codesigned: Optional[dict[str, Any]] = None,
) -> Optional[AnimationDirectionV2]:
    """Build a DiffEvolutionPayload from before/after code snippets."""
    before_code = (codesigned or {}).get("before_code") or scene.visual_brief.get("before_code")
    after_code = (codesigned or {}).get("after_code") or scene.visual_brief.get("after_code")
    if not before_code or not after_code:
        return None

    file_path = ev_refs[0].file_path if ev_refs else "module.py"
    sides: list[Literal["before", "after", "split"]] = ["before", "split", "after"]
    steps = [
        DiffEvolutionStepV2(
            startFrame=s_f,
            endFrame=e_f,
            focusSide=sides[min(idx, len(sides) - 1)],
            highlightBeforeLines=[1, 2],
            highlightAfterLines=[1, 2],
            caption=cap,
        )
        for idx, (s_f, e_f, cap) in enumerate(windows)
    ]

    return AnimationDirectionV2(
        sceneId=scene.scene_id,
        primitive="diff_evolution",
        title=scene.title,
        subtitle=file_path,
        provenance="static_inference",
        durationFrames=duration_frames,
        evidence=ev_refs,
        payload=DiffEvolutionPayload(
            filePath=file_path,
            beforeCode=str(before_code),
            afterCode=str(after_code),
            steps=steps,
        ),
    )
