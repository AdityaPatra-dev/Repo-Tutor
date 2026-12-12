"""
RepoTutor Remotion Bridge
-------------------------
Serializes SceneSpec evidence into props JSON and renders code-walkthrough
and contributor terminal scenes via `npx remotion render`.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Optional

from src.assets.library import resolve_icon_data_uri
from src.config import EvidenceRef, SceneSpec


def extract_source_lines(repo_dir: Path, evidence: EvidenceRef) -> str:
    """Extract exact source lines from `repo_dir` using an EvidenceRef."""
    file_path = (repo_dir / evidence.file_path).resolve()
    if not file_path.is_file():
        return f"# Missing file: {evidence.file_path}"
    lines = file_path.read_text(encoding="utf-8", errors="replace").splitlines()
    start = max(1, evidence.start_line) - 1
    end = min(len(lines), evidence.end_line)
    return "\n".join(lines[start:end])


def create_props_json(scene: SceneSpec, repo_dir: Path, video_dir: Path) -> Path:
    """Create `<scene_id>_props.json` for Remotion."""
    code = ""
    file_path = ""
    language = "python"
    highlight_lines: list[int] = [1, 2, 3]

    if scene.evidence:
        ev = scene.evidence[0]
        code = extract_source_lines(repo_dir, ev)
        file_path = ev.file_path
        ext = Path(file_path).suffix.lower()
        language = {
            ".py": "python",
            ".ts": "typescript",
            ".tsx": "typescript",
            ".js": "javascript",
            ".jsx": "javascript",
            ".go": "go",
            ".rs": "rust",
        }.get(ext, "text")
        highlight_lines = list(range(1, min(8, len(code.splitlines()) + 1)))

    total_lines = max(1, len(code.splitlines()))
    beats_payload = []
    if scene.beats:
        num_beats = len(scene.beats)
        window = max(4, min(8, total_lines // max(1, num_beats) + 2))
        for i, b in enumerate(scene.beats):
            start_idx = min(total_lines, max(1, int(i * total_lines / num_beats) + 1))
            end_idx = min(total_lines, start_idx + window - 1)
            beats_payload.append({
                "startSec": b.start_sec,
                "endSec": b.end_sec,
                "caption": b.text,
                "highlightLines": list(range(start_idx, end_idx + 1)),
            })

    preset = scene.visual_brief.get("remocn_preset")
    if not preset and scene.scene_kind in ("architecture", "overview", "data_flow", "prerequisite_primer"):
        text_blob = f"{scene.title} {scene.narration_script}".lower()
        if any(k in text_blob for k in ("neural", "llm", "agent", "model", "ai")):
            preset = "neural-pulse"
        elif any(k in text_blob for k in ("docker", "deploy", "ci", "build", "container")):
            preset = "deploy-pipeline"
        elif any(k in text_blob for k in ("tree", "branch", "folder")):
            preset = "branch-tree"
        elif any(k in text_blob for k in ("data", "stream", "sankey")):
            preset = "sankey-flow"
        else:
            preset = "flow-builder"

    props = {
        "code": code or scene.narration_script,
        "language": language,
        "filePath": file_path or "README.md",
        "iconUri": resolve_icon_data_uri(language or file_path, default="code"),
        "remocnPreset": preset,
        "flowNodes": scene.visual_brief.get("nodes", []),
        "flowEdges": scene.visual_brief.get("edges", []),
        "highlightLines": highlight_lines,
        "beats": beats_payload,
        "title": scene.title,
        "durationSec": float(scene.duration_sec or 10.0),
        "sceneId": scene.scene_id,
        "sceneKind": scene.scene_kind,
        "setupCommands": scene.visual_brief.get("setup_commands", []),
        "testCommands": scene.visual_brief.get("test_commands", []),
    }

    props_path = video_dir / f"{scene.scene_id}_props.json"
    props_path.write_text(json.dumps(props, indent=2), encoding="utf-8")
    return props_path


QUALITY_PROFILES: dict[str, dict[str, str]] = {
    "preview": {"scale": "0.667", "crf": "18", "label": "720p Preview"},
    "balanced": {"scale": "1", "crf": "14", "label": "1080p Balanced"},
    "studio": {"scale": "2", "crf": "8", "label": "4K Studio"},
}


def bundle_remotion(bundle_out: Path) -> Optional[Path]:
    """Bundle Remotion once per course run so every scene reuses the same bundle."""
    remotion_dir = Path(__file__).resolve().parent.parent.parent / "remotion"
    bundle_out.mkdir(parents=True, exist_ok=True)
    try:
        res = subprocess.run(
            ["npx", "remotion", "bundle", "src/index.ts", "--out-dir", str(bundle_out.resolve())],
            cwd=str(remotion_dir),
            capture_output=True,
            text=True,
            timeout=180,
        )
        if res.returncode == 0 and (bundle_out / "index.html").is_file():
            return bundle_out
    except Exception:
        pass
    return None


def run_remotion_render(
    props_path: Path,
    output_mp4: Path,
    composition_id: str = "RepoTutorScene",
    quality: str = "balanced",
    bundle_dir: Optional[Path] = None,
    concurrency: Optional[int] = None,
    timeout_sec: int = 300,
) -> Optional[Path]:
    """Run `npx remotion render` using a pre-built bundle (if provided) and quality profile."""
    remotion_dir = Path(__file__).resolve().parent.parent.parent / "remotion"
    profile = QUALITY_PROFILES.get(quality, QUALITY_PROFILES["balanced"])
    entry = str(bundle_dir.resolve()) if (bundle_dir and (bundle_dir / "index.html").is_file()) else "src/index.ts"
    cmd = [
        "npx",
        "remotion",
        "render",
        entry,
        composition_id,
        str(output_mp4.resolve()),
        "--props",
        str(props_path.resolve()),
        "--image-format",
        "png",
        "--scale",
        profile["scale"],
        "--crf",
        profile["crf"],
        "--overwrite",
    ]
    if concurrency and concurrency > 0:
        cmd.extend(["--concurrency", str(concurrency)])
    try:
        result = subprocess.run(
            cmd,
            cwd=str(remotion_dir),
            capture_output=True,
            text=True,
            timeout=max(300, timeout_sec),
        )
        if result.returncode != 0:
            print(f"Remotion render failed:\n{result.stderr[-800:]}")
            return None
        if output_mp4.exists() and output_mp4.stat().st_size > 0:
            return output_mp4
        return None
    except subprocess.TimeoutExpired:
        print("Remotion render timed out")
        return None
    except Exception as e:
        print(f"Remotion error: {e}")
        return None


async def render_remotion_scene(
    scene: SceneSpec,
    repo_dir: Path,
    out_dir: Path,
    max_retries: int = 2,
) -> Path:
    """Render a Remotion scene from SceneSpec and update `scene.video_path`."""
    video_dir = out_dir / "video"
    video_dir.mkdir(parents=True, exist_ok=True)
    output_mp4 = video_dir / f"{scene.scene_id}.mp4"
    props_path = create_props_json(scene, repo_dir, video_dir)

    for attempt in range(max_retries):
        rendered = run_remotion_render(props_path, output_mp4)
        if rendered:
            scene.video_path = str(rendered.relative_to(out_dir))
            print(f"✓ Remotion rendered: {rendered}")
            return rendered
        print(f"Remotion attempt {attempt + 1} failed, retrying...")

    raise RuntimeError(f"Failed to render Remotion scene {scene.scene_id} after {max_retries} attempts")


def render_v2_direction(
    direction: Any,
    out_dir: Path,
    quality: str = "studio",
    bundle_dir: Optional[Path] = None,
    concurrency: Optional[int] = None,
    max_retries: int = 2,
) -> Path:
    """Serialize a validated AnimationDirectionV2 and render via `RepoTutorV2Scene`."""
    video_dir = out_dir / "video"
    video_dir.mkdir(parents=True, exist_ok=True)
    props_path = video_dir / f"{direction.sceneId}_v2_props.json"
    props_path.write_text(direction.model_dump_json(indent=2, by_alias=True), encoding="utf-8")
    output_mp4 = video_dir / f"{direction.sceneId}_v2.mp4"
    est_timeout = max(300, int(getattr(direction, "durationFrames", 300) * 0.6))
    for attempt in range(max_retries):
        rendered = run_remotion_render(
            props_path,
            output_mp4,
            composition_id="RepoTutorV2Scene",
            quality=quality,
            bundle_dir=bundle_dir,
            concurrency=concurrency,
            timeout_sec=est_timeout,
        )
        if rendered:
            return rendered
        print(f"V2 Remotion attempt {attempt + 1} failed for {direction.sceneId}, retrying...")
    raise RuntimeError(f"Failed to render V2 scene {direction.sceneId} after {max_retries} attempts")

