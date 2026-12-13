"""
Portable Secret-Free Render Package Exporter & Worker
-----------------------------------------------------
Packages `course_plan.json`, `audio/`, `video/*_v2_props.json`, and `.remotion_bundle/`
for offline or cloud (e.g., Kaggle T4 x2) rendering without exposing `.env` or API keys.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from src.composer.video_composer import compose_course_video
from src.config import CoursePlan
from src.renderers.remotion_bridge import QUALITY_PROFILES, run_remotion_render

_BLOCKED_NAMES = {".env", ".env.local", "secrets.json", "credentials.json"}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _is_blocked(path: Path) -> bool:
    low = path.name.lower()
    return low in _BLOCKED_NAMES or low.endswith(".pem") or low.endswith(".key")


def export_render_package(
    project_out: Path,
    package_dir: Optional[Path] = None,
    quality: str = "balanced",
) -> Path:
    """Export a self-contained, secret-free render_package/ from `output/<project>`."""
    project_out = project_out.resolve()
    plan_path = project_out / "course_plan.json"
    if not plan_path.is_file():
        raise FileNotFoundError(f"Missing course_plan.json in {project_out}")

    pkg = (package_dir or (project_out / "render_package")).resolve()
    if pkg.exists():
        shutil.rmtree(pkg)
    pkg.mkdir(parents=True, exist_ok=True)

    # 1. Copy course_plan.json
    shutil.copy2(plan_path, pkg / "course_plan.json")
    plan = CoursePlan.model_validate_json(plan_path.read_text(encoding="utf-8"))

    # 2. Copy audio assets
    audio_src = project_out / "audio"
    if audio_src.is_dir():
        audio_dst = pkg / "audio"
        audio_dst.mkdir(parents=True, exist_ok=True)
        for item in audio_src.iterdir():
            if item.is_file() and not _is_blocked(item):
                shutil.copy2(item, audio_dst / item.name)

    # 3. Copy V2 props JSONs
    video_src = project_out / "video"
    props_count = 0
    if video_src.is_dir():
        video_dst = pkg / "video"
        video_dst.mkdir(parents=True, exist_ok=True)
        for item in video_src.glob("*_v2_props.json"):
            if item.is_file() and not _is_blocked(item):
                shutil.copy2(item, video_dst / item.name)
                props_count += 1

    # 4. Copy pre-built Remotion bundle if present
    bundle_src = project_out / ".remotion_bundle"
    has_bundle = (bundle_src / "index.html").is_file()
    if has_bundle:
        shutil.copytree(bundle_src, pkg / ".remotion_bundle", dirs_exist_ok=True)

    # 5. Write manifest.json & checksums.json
    manifest: dict[str, Any] = {
        "schema": "repotutor.render_package.v1",
        "project_name": plan.project_name,
        "quality": quality if quality in QUALITY_PROFILES else "balanced",
        "props_count": props_count,
        "has_remotion_bundle": has_bundle,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    (pkg / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    checksums: dict[str, str] = {}
    for f in sorted(pkg.rglob("*")):
        if f.is_file() and f.name != "checksums.json":
            rel = f.relative_to(pkg).as_posix()
            checksums[rel] = _sha256_file(f)
    (pkg / "checksums.json").write_text(json.dumps(checksums, indent=2), encoding="utf-8")
    return pkg


def verify_render_package(package_dir: Path) -> list[str]:
    """Verify every file listed in checksums.json matches its SHA-256."""
    pkg = package_dir.resolve()
    cs_path = pkg / "checksums.json"
    if not cs_path.is_file():
        return ["Missing checksums.json"]
    checksums = json.loads(cs_path.read_text(encoding="utf-8"))
    errors: list[str] = []
    for rel, expected in checksums.items():
        target = pkg / rel
        if not target.is_file():
            errors.append(f"Missing file: {rel}")
        elif _sha256_file(target) != expected:
            errors.append(f"Checksum mismatch: {rel}")
    return errors


def render_from_package(
    package_dir: Path,
    quality: Optional[str] = None,
    concurrency: Optional[int] = None,
) -> Path:
    """Render all scenes and compose `course.mp4` from a portable render_package."""
    pkg = package_dir.resolve()
    errors = verify_render_package(pkg)
    if errors:
        raise RuntimeError(f"Invalid render_package: {errors}")

    manifest = json.loads((pkg / "manifest.json").read_text(encoding="utf-8"))
    chosen_quality = quality or manifest.get("quality", "balanced")
    plan = CoursePlan.model_validate_json((pkg / "course_plan.json").read_text(encoding="utf-8"))
    bundle_dir = pkg / ".remotion_bundle"
    use_bundle = bundle_dir if (bundle_dir / "index.html").is_file() else None

    video_dir = pkg / "video"
    video_dir.mkdir(parents=True, exist_ok=True)
    seen_scene_ids: set[str] = set()
    for ch in plan.chapters:
        deduped_scenes = []
        for scene in ch.scenes:
            if scene.scene_id in seen_scene_ids:
                continue
            seen_scene_ids.add(scene.scene_id)
            props_path = video_dir / f"{scene.scene_id}_v2_props.json"
            if not props_path.is_file():
                deduped_scenes.append(scene)
                continue
            out_mp4 = video_dir / f"{scene.scene_id}_v2.mp4"
            if not (out_mp4.is_file() and out_mp4.stat().st_size > 0):
                rendered = run_remotion_render(
                    props_path,
                    out_mp4,
                    composition_id="RepoTutorV2Scene",
                    quality=chosen_quality,
                    bundle_dir=use_bundle,
                    concurrency=concurrency,
                )
                if not rendered:
                    raise RuntimeError(f"Failed rendering {scene.scene_id} from package")
            scene.video_path = str(out_mp4.relative_to(pkg))
            if scene.audio_path:
                audio_name = Path(scene.audio_path).name
                if (pkg / "audio" / audio_name).is_file():
                    scene.audio_path = f"audio/{audio_name}"
            deduped_scenes.append(scene)
        ch.scenes = deduped_scenes

    return compose_course_video(plan, pkg)
