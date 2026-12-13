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
import tempfile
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
    start_chapter: Optional[int] = None,
    end_chapter: Optional[int] = None,
    skip_compose: bool = False,
) -> Path:
    """Render all scenes (optionally filtered by chapter range) and optionally compose `course.mp4`."""
    pkg = package_dir.resolve()
    errors = verify_render_package(pkg)
    if errors:
        raise RuntimeError(f"Invalid render_package: {errors}")

    manifest = json.loads((pkg / "manifest.json").read_text(encoding="utf-8"))
    chosen_quality = quality or manifest.get("quality", "balanced")
    plan = CoursePlan.model_validate_json((pkg / "course_plan.json").read_text(encoding="utf-8"))

    if start_chapter is not None or end_chapter is not None:
        chapters_to_render = []
        for idx, ch in enumerate(plan.chapters, start=1):
            chapter_idx = ch.order if ch.order is not None else idx
            if start_chapter is not None and chapter_idx < start_chapter:
                continue
            if end_chapter is not None and chapter_idx > end_chapter:
                continue
            chapters_to_render.append(ch)
        plan.chapters = chapters_to_render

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

    batch_manifest: dict[str, Any] = {
        "start_chapter": start_chapter,
        "end_chapter": end_chapter,
        "expected_scene_ids": [s.scene_id for ch in plan.chapters for s in ch.scenes],
        "rendered_scenes": [
            {
                "scene_id": scene.scene_id,
                "video_path": scene.video_path,
                "chapter_id": scene.chapter_id,
            }
            for ch in plan.chapters
            for scene in ch.scenes
            if scene.video_path
        ],
    }
    (pkg / "batch_manifest.json").write_text(json.dumps(batch_manifest, indent=2), encoding="utf-8")

    if skip_compose:
        return pkg
    return compose_course_video(plan, pkg)


def compose_from_batches(package_dir: Path, batch_dirs: list[Path], output_mp4: Path) -> Path:
    """Gather rendered scene MP4s from multiple batch directories and compose the final course MP4."""
    pkg = package_dir.resolve()
    plan = CoursePlan.model_validate_json((pkg / "course_plan.json").read_text(encoding="utf-8"))
    expected_scenes = [scene.scene_id for ch in plan.chapters for scene in ch.scenes]

    found_mp4s: dict[str, Path] = {}
    for batch_dir in batch_dirs:
        if not batch_dir.is_dir():
            continue
        manifest_path = batch_dir / "batch_manifest.json"
        if manifest_path.is_file():
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                for entry in manifest.get("rendered_scenes") or []:
                    sid = entry.get("scene_id")
                    vp = entry.get("video_path")
                    if sid and vp and (batch_dir / vp).is_file():
                        found_mp4s[sid] = (batch_dir / vp).resolve()
            except Exception:
                pass
        for mp4_file in list(batch_dir.glob("*.mp4")) + list((batch_dir / "video").glob("*.mp4") if (batch_dir / "video").is_dir() else []):
            name = mp4_file.name
            if name.endswith("_v2.mp4"):
                found_mp4s.setdefault(name[:-7], mp4_file.resolve())

    missing = [sid for sid in expected_scenes if sid not in found_mp4s]
    if missing:
        raise FileNotFoundError(f"Missing rendered MP4s for scenes: {', '.join(missing)}")

    with tempfile.TemporaryDirectory() as tmp_root:
        tmp_pkg = Path(tmp_root) / "composed_package"
        tmp_pkg.mkdir(parents=True, exist_ok=True)
        for src in (pkg / "audio", pkg / ".remotion_bundle"):
            if src.is_dir():
                shutil.copytree(src, tmp_pkg / src.name, dirs_exist_ok=True)
        tmp_video = tmp_pkg / "video"
        tmp_video.mkdir(parents=True, exist_ok=True)
        for ch in plan.chapters:
            for scene in ch.scenes:
                src_mp4 = found_mp4s[scene.scene_id]
                dst_mp4 = tmp_video / src_mp4.name
                shutil.copy2(src_mp4, dst_mp4)
                scene.video_path = str(dst_mp4.relative_to(tmp_pkg))
                if scene.audio_path:
                    audio_name = Path(scene.audio_path).name
                    if (tmp_pkg / "audio" / audio_name).is_file():
                        scene.audio_path = f"audio/{audio_name}"
        (tmp_pkg / "course_plan.json").write_text(plan.model_dump_json(indent=2), encoding="utf-8")
        composed = compose_course_video(plan, tmp_pkg)
        output_mp4 = Path(output_mp4).resolve()
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        if composed.resolve() != output_mp4 and composed.is_file():
            shutil.copy2(composed, output_mp4)
            return output_mp4
        return composed
