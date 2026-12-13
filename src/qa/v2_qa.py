"""
Repo-Tutor V2 Four-Layer QA Gate
--------------------------------
Stage 6: Structural, Geometric, Temporal, and Rendered-Media verification
before accepting or shipping any V2 scene or final course.mp4.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel, Field

from src.curriculum.v2_schema import (
    AnimationDirectionV2,
    ArchFlowPayload,
    ExecutionTracePayload,
    MagicCodePayload,
    MemoryStatePayload,
    RepoIntroPayload,
    SequenceFlowPayload,
    TerminalDemoPayload,
    DiffEvolutionPayload,
    validate_direction,
)


class QAReport(BaseModel):
    scene_id: str
    passed: bool
    structural_errors: list[str] = Field(default_factory=list)
    geometric_errors: list[str] = Field(default_factory=list)
    temporal_errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def _check_steps_temporal(
    steps: list[Any],
    total_frames: int,
    min_hold_frames: int = 30,
) -> list[str]:
    errors: list[str] = []
    if not steps:
        return ["No steps defined"]
    for idx, step in enumerate(steps):
        dur = step.endFrame - step.startFrame + 1
        if step.endFrame < step.startFrame:
            errors.append(f"Step {idx} has endFrame < startFrame ({step.endFrame} < {step.startFrame})")
        elif dur < min_hold_frames:
            errors.append(f"Step {idx} hold too short ({dur} frames < {min_hold_frames})")
        if step.endFrame >= total_frames:
            errors.append(f"Step {idx} endFrame {step.endFrame} >= durationFrames {total_frames}")
    for a, b in zip(steps, steps[1:]):
        if b.startFrame > a.endFrame + 1:
            errors.append(f"Temporal gap between frame {a.endFrame} and {b.startFrame}")
    return errors


def audit_direction(
    direction: AnimationDirectionV2,
    repo_dir: Optional[Path] = None,
    min_hold_frames: int = 30,
) -> QAReport:
    """Run Structural, Geometric, and Temporal QA on an AnimationDirectionV2."""
    structural = validate_direction(direction, repo_dir=repo_dir)
    geometric: list[str] = []
    temporal: list[str] = []
    warnings: list[str] = []

    p = direction.payload

    if isinstance(p, RepoIntroPayload):
        if len(p.caption) > 180:
            geometric.append(f"RepoIntro caption too long ({len(p.caption)} > 180 chars)")
        if len(p.treeItems) > 8:
            geometric.append(f"RepoIntro treeItems overflow ({len(p.treeItems)} > 8)")

    elif isinstance(p, ArchFlowPayload):
        temporal.extend(_check_steps_temporal(p.steps, direction.durationFrames, min_hold_frames))
        node_ids = {n.id for n in p.nodes}
        if len(p.nodes) > 10:
            warnings.append(f"ArchFlow has {len(p.nodes)} nodes; consider splitting scene for readability")
        for n in p.nodes:
            if len(n.label) > 32:
                geometric.append(f"Arch node label too long: {n.label!r}")
        for e in p.edges:
            if e.source not in node_ids or e.target not in node_ids:
                structural.append(f"Arch edge {e.id} references unknown node ({e.source} -> {e.target})")
            if e.label and len(e.label) > 18:
                warnings.append(f"Edge label {e.label!r} may crowd narrow layer spacing")
        for s in p.steps:
            if len(s.caption) > 180:
                geometric.append(f"Arch step caption too long ({len(s.caption)} > 180 chars)")

    elif isinstance(p, MagicCodePayload):
        temporal.extend(_check_steps_temporal(p.steps, direction.durationFrames, min_hold_frames))
        for idx, s in enumerate(p.steps):
            lines = s.code.splitlines()
            max_line = max(1, len(lines))
            for hl in s.highlightLines:
                if hl < 1 or hl > max_line:
                    structural.append(f"MagicCode step {idx} highlightLine {hl} out of bounds 1..{max_line}")
            if len(lines) > 22:
                geometric.append(f"MagicCode step {idx} has {len(lines)} lines (> 22 max for 20px legibility)")
            for line_no, line in enumerate(lines, start=1):
                if len(line) > 88:
                    geometric.append(f"MagicCode step {idx} line {line_no} exceeds 88 chars ({len(line)})")
            if len(s.caption) > 180:
                geometric.append(f"MagicCode step {idx} caption too long ({len(s.caption)} > 180 chars)")

    elif isinstance(p, ExecutionTracePayload):
        temporal.extend(_check_steps_temporal(p.steps, direction.durationFrames, min_hold_frames))
        lines = p.code.splitlines()
        if len(lines) > 200:
            warnings.append(f"ExecutionTrace has {len(lines)} lines (> 200; consider splitting into multiple scenes)")
        for line_no, line in enumerate(lines, start=1):
            if len(line) > 76:
                geometric.append(f"ExecutionTrace line {line_no} exceeds 76 chars ({len(line)})")
        for idx, s in enumerate(p.steps):
            if len(s.caption) > 180:
                geometric.append(f"ExecutionTrace step {idx} caption too long ({len(s.caption)} > 180 chars)")

    elif isinstance(p, SequenceFlowPayload):
        actor_ids = {a.id for a in p.actors}
        if len(p.actors) > 6:
            geometric.append(f"SequenceFlow has {len(p.actors)} actors (> 6 max)")
        for m in p.messages:
            if m.from_actor not in actor_ids or m.to not in actor_ids:
                structural.append(f"Sequence message {m.id} references unknown actor ({m.from_actor} -> {m.to})")
            if m.startFrame >= direction.durationFrames:
                temporal.append(f"Sequence message {m.id} starts at {m.startFrame} >= durationFrames")
            if len(m.caption) > 180:
                geometric.append(f"Sequence message {m.id} caption too long ({len(m.caption)} > 180 chars)")

    elif isinstance(p, MemoryStatePayload):
        temporal.extend(_check_steps_temporal(p.steps, direction.durationFrames, min_hold_frames))
        for idx, s in enumerate(p.steps):
            heap_ids = {h.id for h in s.heapObjects}
            for sv in s.stackVars:
                if sv.refId and sv.refId not in heap_ids:
                    structural.append(f"MemoryState step {idx} stackVar {sv.name!r} refId {sv.refId!r} not in heapObjects")
            if len(s.stackVars) > 7:
                geometric.append(f"MemoryState step {idx} stackVars overflow ({len(s.stackVars)} > 7)")
            if len(s.heapObjects) > 3:
                geometric.append(f"MemoryState step {idx} heapObjects overflow ({len(s.heapObjects)} > 3)")

    elif isinstance(p, DiffEvolutionPayload):
        temporal.extend(_check_steps_temporal(p.steps, direction.durationFrames, min_hold_frames))
        if not p.beforeCode.strip() or not p.afterCode.strip():
            structural.append("DiffEvolution beforeCode and afterCode must be non-empty")
        for idx, s in enumerate(p.steps):
            if len(s.caption) > 180:
                geometric.append(f"Step {idx} caption too long ({len(s.caption)} > 180 chars)")

    elif isinstance(p, TerminalDemoPayload):
        temporal.extend(_check_steps_temporal(p.steps, direction.durationFrames, min_hold_frames))
        for idx, s in enumerate(p.steps):
            if len(s.caption) > 180:
                geometric.append(f"Step {idx} caption too long ({len(s.caption)} > 180 chars)")

    passed = not (structural or geometric or temporal)
    return QAReport(
        scene_id=direction.sceneId,
        passed=passed,
        structural_errors=structural,
        geometric_errors=geometric,
        temporal_errors=temporal,
        warnings=warnings,
    )


def probe_video_metrics(mp4_path: Path) -> dict[str, Any]:
    """Run ffprobe and return stream + format metrics."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration,size,bit_rate:stream=codec_type,codec_name,profile,width,height,r_frame_rate",
        "-of",
        "json",
        str(mp4_path),
    ]
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def verify_rendered_mp4(
    mp4_path: Path,
    expected_width: int = 1920,
    expected_height: int = 1080,
    require_audio: bool = False,
) -> list[str]:
    """Verify rendered MP4 dimensions, non-zero duration, and optional audio stream."""
    if not mp4_path.is_file() or mp4_path.stat().st_size == 0:
        return [f"Missing or empty MP4: {mp4_path}"]
    info = probe_video_metrics(mp4_path)
    streams = info.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    errors: list[str] = []
    if not video:
        errors.append("No video stream found")
    else:
        w, h = int(video.get("width") or 0), int(video.get("height") or 0)
        if w < expected_width or h < expected_height:
            errors.append(
                f"Resolution below minimum {w}x{h} "
                f"(expected >= {expected_width}x{expected_height})"
            )
    if require_audio and not audio:
        errors.append("No audio stream found")
    dur = float(info.get("format", {}).get("duration", 0) or 0)
    if dur <= 0:
        errors.append(f"Invalid duration: {dur}")
    return errors


def verify_keyframes_not_blank(mp4_path: Path, sample_count: int = 3) -> list[str]:
    """Sample keyframes from an MP4 via ffmpeg and verify none are solid/blank frames."""
    if not mp4_path.is_file() or mp4_path.stat().st_size == 0:
        return [f"Missing or empty MP4: {mp4_path}"]
    try:
        info = probe_video_metrics(mp4_path)
        dur = float(info.get("format", {}).get("duration", 0) or 0)
    except Exception as exc:
        return [f"Failed probing {mp4_path.name}: {exc}"]
    if dur <= 0:
        return [f"Invalid duration for keyframe check: {dur}"]

    errors: list[str] = []
    for i in range(sample_count):
        ts = min(max(0.05, dur * (i + 0.5) / sample_count), max(0.05, dur - 0.05))
        proc = subprocess.run(
            [
                "ffmpeg",
                "-v", "error",
                "-ss", f"{ts:.3f}",
                "-i", str(mp4_path),
                "-vframes", "1",
                "-vf", "scale=16:16",
                "-f", "rawvideo",
                "-pix_fmt", "gray",
                "pipe:1",
            ],
            capture_output=True,
        )
        if proc.returncode != 0 or len(proc.stdout) < 64:
            errors.append(f"Failed extracting keyframe at {ts:.2f}s")
            continue
        pixels = proc.stdout
        if max(pixels) - min(pixels) < 3:
            errors.append(f"Blank/solid frame detected at {ts:.2f}s in {mp4_path.name}")
    return errors
