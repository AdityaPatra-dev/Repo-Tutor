"""
RepoTutor CLI
-------------
End-to-end entrypoint: `python -m src.cli generate <repo_url_or_path>`
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console

from src.audio.tts_engine import synthesize_course_audio
from src.audio.word_sync import SceneTimingTrack, WordTiming, synthesize_segmented_audio, synthesize_with_word_timings
from src.composer.html_companion import generate_companion_site
from src.composer.video_composer import compose_course_video
from src.curriculum.planner import build_course_plan, estimate_course_cost
from src.curriculum.v2_storyboarder import build_deterministic_direction, codesign_scene_async
from src.curriculum.validator import validate_course_plan
from src.ingest.pipeline import build_knowledge_base
from src.ingest.repo_fetcher import _derive_project_name
from src.qa.v2_qa import audit_direction, verify_rendered_mp4
from src.renderers.manim_engine.engine import render_all_manim_scenes
from src.renderers.remotion_bridge import bundle_remotion, render_remotion_scene, render_v2_direction

cli = typer.Typer(help="RepoTutor: Turn GitHub repositories into animated learning courses.")
console = Console()


def _atomic_write_text(path: Path, content: str) -> None:
    """Write text atomically via a temporary file + os.replace so interrupts never corrupt state."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(content, encoding="utf-8")
    os.replace(tmp_path, path)


async def _run_pipeline(
    repo_url_or_path: str,
    output_dir: Path,
    max_chapters: int = 4,
    skip_vlm: bool = False,
    no_llm: bool = False,
    v2: bool = True,
    full_course: bool = False,
    resume: bool = True,
    quality: str = "balanced",
    concurrency: Optional[int] = None,
    mode: Optional[str] = None,
    trace_runtime: bool = False,
    hybrid_manim: bool = False,
    prepare_only: bool = False,
) -> None:
    # Phase 2: Deterministic Ingestion & Code Graph
    proj_name = _derive_project_name(repo_url_or_path)
    candidate_out = output_dir / proj_name
    candidate_kb = candidate_out / "knowledge_base.json"
    candidate_repo = (
        candidate_out / "repo"
        if repo_url_or_path.startswith(("http://", "https://", "git@"))
        else Path(repo_url_or_path).resolve()
    )
    if resume and candidate_kb.is_file() and candidate_repo.is_dir():
        from src.config import RepoKnowledgeBase
        console.print("[bold cyan]Phase 2:[/bold cyan] Resuming existing knowledge_base.json...")
        kb = RepoKnowledgeBase.model_validate_json(candidate_kb.read_text(encoding="utf-8"))
        project_out = output_dir / kb.project_name
        repo_dir = (
            project_out / "repo"
            if repo_url_or_path.startswith(("http://", "https://", "git@"))
            else Path(repo_url_or_path).resolve()
        )
    else:
        console.print("[bold cyan]Phase 2:[/bold cyan] Ingesting repository & building code graph...")
        kb = build_knowledge_base(repo_url_or_path, output_dir=output_dir)
        project_out = output_dir / kb.project_name
        repo_dir = (
            project_out / "repo"
            if repo_url_or_path.startswith(("http://", "https://", "git@"))
            else Path(repo_url_or_path).resolve()
        )

    # Phase 3: Curriculum Planning & Evidence Validation
    plan_path = project_out / "course_plan.json"
    if resume and plan_path.is_file():
        from src.config import CoursePlan
        console.print("[bold cyan]Phase 3:[/bold cyan] Resuming existing course_plan.json...")
        plan = CoursePlan.model_validate_json(plan_path.read_text(encoding="utf-8"))
    else:
        console.print("[bold cyan]Phase 3:[/bold cyan] Planning curriculum & validating evidence...")
        plan = build_course_plan(
            kb,
            repo_dir,
            output_dir=output_dir,
            max_chapters=max_chapters,
            use_llm=not no_llm,
            full_course=full_course,
            mode=mode,
        )
    report = validate_course_plan(plan, repo_dir)
    console.print(
        f"  Evidence check: {report.verified_count}/{report.total_refs} verified "
        f"(passed={report.passed})"
    )
    preview = estimate_course_cost(plan, quality=quality)
    console.print(
        f"  [dim]Pre-render preview:[/dim] {preview['chapters']} chapters, {preview['scenes']} scenes, "
        f"~{preview['estimated_duration_sec']}s video, ~{preview['estimated_llm_calls']} LLM calls, "
        f"~{preview['estimated_render_minutes']} min CPU render ({quality})"
    )

    if v2 and not no_llm:
        all_scenes = [s for ch in plan.chapters for s in ch.scenes]
        console.print(f"[bold cyan]Phase 3B (V2):[/bold cyan] Co-designing narration & visual cues ({len(all_scenes)} scenes)...")
        dirty = False
        try:
            for s_idx, scene in enumerate(all_scenes, start=1):
                if resume and "codesigned" in scene.visual_brief:
                    console.print(f"  [{s_idx}/{len(all_scenes)}] ↻ Resumed co-design {scene.scene_id}")
                    continue
                await codesign_scene_async(scene, repo_dir, kb=kb)
                if "codesigned" in scene.visual_brief:
                    _atomic_write_text(plan_path, plan.model_dump_json(indent=2))
                    dirty = False
                    console.print(f"  [{s_idx}/{len(all_scenes)}] ✓ Co-designed {scene.scene_id} ({len(scene.visual_brief['codesigned']['segments'])} segments)")
                else:
                    console.print(f"  [{s_idx}/{len(all_scenes)}] · Deterministic fallback for {scene.scene_id}")
                await asyncio.sleep(0.5)
        finally:
            if dirty:
                _atomic_write_text(plan_path, plan.model_dump_json(indent=2))

    # Phase 4: Edge TTS Narration & Timing Sync
    console.print("[bold cyan]Phase 4:[/bold cyan] Synthesizing Edge TTS narration...")
    plan = await synthesize_course_audio(plan, output_dir)

    timing_tracks: dict[str, SceneTimingTrack] = {}
    segment_windows_map: dict[str, list[tuple[int, int]]] = {}
    seg0_words_map: dict[str, list[WordTiming]] = {}
    if v2:
        console.print("[bold cyan]Phase 4B (V2):[/bold cyan] Capturing frame-exact audio timings...")
        audio_dir = project_out / "audio"
        phase4b_dirty = False
        try:
            for ch in plan.chapters:
                for scene in ch.scenes:
                    if not scene.audio_path:
                        continue
                    mp3_path = output_dir / scene.audio_path
                    if not mp3_path.is_file():
                        mp3_path = project_out / "audio" / Path(scene.audio_path).name
                    codesigned = scene.visual_brief.get("codesigned")
                    if isinstance(codesigned, dict) and codesigned.get("segments"):
                        seg_texts = [str(s["spoken_text"]) for s in codesigned["segments"] if s.get("spoken_text")]
                        if seg_texts:
                            texts_hash = hashlib.sha256("\n".join(seg_texts).encode("utf-8")).hexdigest()[:16]
                            segcache_path = audio_dir / f"{scene.scene_id}_segcache.json"
                            if resume and mp3_path.is_file() and segcache_path.is_file():
                                try:
                                    cached = json.loads(segcache_path.read_text(encoding="utf-8"))
                                    if cached.get("texts_hash") == texts_hash:
                                        wins = [(int(w[0]), int(w[1])) for w in cached["segment_windows"]]
                                        tot_ms = int(cached["total_duration_ms"])
                                        s0_words = [WordTiming(**w) for w in cached.get("seg0_words", [])]
                                        segment_windows_map[scene.scene_id] = wins
                                        seg0_words_map[scene.scene_id] = s0_words
                                        scene.duration_sec = tot_ms / 1000.0
                                        console.print(f"  ↻ Resumed {scene.scene_id}: {len(wins)} audio segments ({tot_ms}ms)")
                                        continue
                                except Exception:
                                    pass
                            try:
                                wins, tot_ms, s0_words = await synthesize_segmented_audio(seg_texts, mp3_path)
                                segment_windows_map[scene.scene_id] = wins
                                seg0_words_map[scene.scene_id] = s0_words
                                scene.duration_sec = tot_ms / 1000.0
                                phase4b_dirty = True
                                _atomic_write_text(
                                    segcache_path,
                                    json.dumps(
                                        {
                                            "texts_hash": texts_hash,
                                            "segment_windows": [list(w) for w in wins],
                                            "total_duration_ms": tot_ms,
                                            "seg0_words": [w.to_dict() for w in s0_words],
                                        },
                                        indent=2,
                                    ),
                                )
                                console.print(f"  ✓ {scene.scene_id}: {len(wins)} exact audio segments ({tot_ms}ms)")
                                continue
                            except Exception as exc:
                                console.print(f"  [yellow]Segmented audio fallback ({scene.scene_id}):[/yellow] {exc}")

                    timings_path = audio_dir / f"{scene.scene_id}_timings.json"
                    if resume and mp3_path.is_file() and timings_path.is_file():
                        try:
                            track = SceneTimingTrack.model_validate_json(timings_path.read_text(encoding="utf-8"))
                            timing_tracks[scene.scene_id] = track
                            console.print(f"  ↻ Resumed {scene.scene_id}: {len(track.words)} word boundaries ({track.duration_ms}ms)")
                            continue
                        except Exception:
                            pass
                    try:
                        track = await synthesize_with_word_timings(
                            scene.narration_script,
                            mp3_path,
                            timings_path,
                        )
                        timing_tracks[scene.scene_id] = track
                        console.print(f"  ✓ {scene.scene_id}: {len(track.words)} word boundaries ({track.duration_ms}ms)")
                    except Exception as exc:
                        console.print(f"  [yellow]WordBoundary fallback ({scene.scene_id}):[/yellow] {exc}")
        finally:
            if phase4b_dirty:
                _atomic_write_text(plan_path, plan.model_dump_json(indent=2))

    if v2:
        observed_trace = None
        if trace_runtime and kb.entry_points:
            from src.trace.python_tracer import run_sandboxed_trace
            for ep in kb.entry_points[:2]:
                if ep.endswith(".py"):
                    observed_trace = run_sandboxed_trace(repo_dir, repo_dir / ep)
                    if observed_trace and observed_trace.events:
                        console.print(f"  ✓ Sandboxed trace captured {len(observed_trace.events)} events from {ep}")
                        break

        if hybrid_manim:
            from src.curriculum.v2_builders import should_use_manim
            manim_v2_scenes = [
                s for ch in plan.chapters for s in ch.scenes
                if should_use_manim(s) and s.scene_kind not in ("overview", "contribute")
            ]
            if manim_v2_scenes:
                console.print(f"  [cyan]Hybrid Manim:[/cyan] rendering {len(manim_v2_scenes)} conceptual/math scenes...")
                await render_all_manim_scenes(manim_v2_scenes, project_out, skip_vlm=skip_vlm)

        console.print(f"[bold cyan]Phase 5 (V2):[/bold cyan] Storyboarding, 4-layer QA & {'exporting render_package' if prepare_only else f'rendering Remotion V2 scenes (quality={quality})'}...")
        import hashlib as _hashlib
        bundle_dir = bundle_remotion(project_out / ".remotion_bundle")
        if bundle_dir:
            console.print("  ✓ Bundled Remotion once for scene reuse")
        all_v2_scenes = [s for ch in plan.chapters for s in ch.scenes]
        (project_out / "video").mkdir(parents=True, exist_ok=True)
        for v_idx, scene in enumerate(all_v2_scenes, start=1):
            if hybrid_manim and scene.video_path:
                continue
            direction = build_deterministic_direction(
                scene,
                repo_dir,
                timing_track=timing_tracks.get(scene.scene_id),
                segment_windows=segment_windows_map.get(scene.scene_id),
                seg0_words=seg0_words_map.get(scene.scene_id),
                observed_trace=observed_trace,
            )
            qa = audit_direction(direction, repo_dir=repo_dir)
            if not qa.passed:
                console.print(
                    f"  [yellow]QA notice ({scene.scene_id}):[/yellow] "
                    f"geom={qa.geometric_errors} temp={qa.temporal_errors}"
                )
            if prepare_only:
                props_path = project_out / "video" / f"{scene.scene_id}_v2_props.json"
                props_path.write_text(direction.model_dump_json(indent=2, by_alias=True), encoding="utf-8")
                console.print(f"  [{v_idx}/{len(all_v2_scenes)}] ✓ Prepared props [{direction.primitive}]: {props_path.name}")
                continue
            cached_mp4 = project_out / "video" / f"{scene.scene_id}_v2.mp4"
            hash_file = project_out / "video" / f"{scene.scene_id}_v2.hash"
            scene_hash = _hashlib.sha256(
                f"{direction.model_dump_json(by_alias=True)}|{quality}".encode("utf-8")
            ).hexdigest()
            if resume and cached_mp4.is_file() and hash_file.is_file():
                try:
                    if hash_file.read_text(encoding="utf-8").strip() == scene_hash:
                        scene.video_path = str(cached_mp4.relative_to(project_out))
                        console.print(f"  ↻ Resumed [{direction.primitive}]: {cached_mp4.name}")
                        continue
                except Exception:
                    pass
            rendered = render_v2_direction(
                direction,
                project_out,
                quality=quality,
                bundle_dir=bundle_dir,
                concurrency=concurrency,
            )
            hash_file.write_text(scene_hash, encoding="utf-8")
            scene.video_path = str(rendered.relative_to(project_out))
            _atomic_write_text(plan_path, plan.model_dump_json(indent=2))
            console.print(f"  [{v_idx}/{len(all_v2_scenes)}] ✓ V2 rendered [{direction.primitive}]: {rendered.name}")

        if prepare_only:
            from src.composer.render_package import export_render_package
            _atomic_write_text(plan_path, plan.model_dump_json(indent=2))
            pkg = export_render_package(project_out, quality=quality)
            total_ch = len(plan.chapters)
            mid = max(1, total_ch // 2)
            console.print(f"\n[bold green]Prepared render_package![/bold green] {pkg}")
            console.print(f"  Total chapters: {total_ch} | Batch A: 1..{mid} | Batch B: {mid + 1}..{total_ch}")
            return
    else:
        # Phase 5A: Manim Conceptual & Architecture Scenes
        console.print("[bold cyan]Phase 5A:[/bold cyan] Rendering Manim scenes...")
        manim_scenes = [s for ch in plan.chapters for s in ch.scenes if s.renderer == "manim"]
        if manim_scenes:
            await render_all_manim_scenes(manim_scenes, project_out, skip_vlm=skip_vlm)

        # Phase 5B: Remotion Code-Walkthrough Scenes
        console.print("[bold cyan]Phase 5B:[/bold cyan] Rendering Remotion code scenes...")
        for ch in plan.chapters:
            for scene in ch.scenes:
                if scene.renderer == "remotion_code":
                    await render_remotion_scene(scene, repo_dir, project_out)

    # Persist updated plan with video_path + duration_sec
    (project_out / "course_plan.json").write_text(plan.model_dump_json(indent=2), encoding="utf-8")

    # Phase 6: Compose Final Course Video & Offline HTML Companion
    console.print("[bold cyan]Phase 6:[/bold cyan] Composing final course.mp4 & HTML companion...")
    course_mp4 = compose_course_video(plan, project_out)
    mp4_errors = verify_rendered_mp4(course_mp4, require_audio=True)
    if mp4_errors:
        console.print(f"  [red]Media QA failed:[/red] {mp4_errors}")
    else:
        console.print("  ✓ Media QA verified: 1920x1080 + audio stream")
    # Pass repo_dir to companion site generation
    repo_dir = (
        project_out / "repo"
        if repo_url_or_path.startswith(("http://", "https://", "git@"))
        else Path(repo_url_or_path).resolve()
    )
    companion_index = generate_companion_site(plan, project_out, repo_dir)

    console.print(f"[bold green]Done![/bold green] Video: {course_mp4} | Companion: {companion_index}")


@cli.command()
def generate(
    repo_url_or_path: str = typer.Argument(..., help="GitHub repository URL or local path"),
    output_dir: Path = typer.Option(Path("output"), help="Output root directory"),
    max_chapters: int = typer.Option(4, help="Maximum chapters to generate"),
    skip_vlm: bool = typer.Option(False, help="Skip VLM layout check"),
    no_llm: bool = typer.Option(False, help="Run deterministically without LLM calls"),
    v2: bool = typer.Option(True, "--v2/--v1", help="Use V2 Remotion-first motion studio pipeline"),
    full_course: bool = typer.Option(False, "--full-course", help="Tour every core source file in depth"),
    resume: bool = typer.Option(True, "--resume/--no-resume", help="Reuse unchanged rendered scene checkpoints"),
    quality: str = typer.Option("balanced", "--quality", help="Render quality profile: preview (720p), balanced (1080p), or studio (4K)"),
    concurrency: Optional[int] = typer.Option(None, "--concurrency", help="Remotion browser render concurrency"),
    mode: Optional[str] = typer.Option(None, "--mode", help="Curriculum scope: quick (6 ch), complete (14 ch), or deep (full repo)"),
    trace_runtime: bool = typer.Option(False, "--trace-runtime", help="Run opt-in sandboxed Python trace on entry points for observed state"),
    hybrid_manim: bool = typer.Option(False, "--hybrid-manim", help="Route conceptual/math scenes to Manim even in V2 mode"),
    prepare_only: bool = typer.Option(False, "--prepare-only", help="Run prep/TTS/storyboards and export render_package/ without rendering MP4s"),
) -> None:
    """Generate a RepoTutor course for a repository."""
    asyncio.run(
        _run_pipeline(
            repo_url_or_path=repo_url_or_path,
            output_dir=output_dir,
            max_chapters=max_chapters,
            skip_vlm=skip_vlm,
            no_llm=no_llm,
            v2=v2,
            full_course=full_course,
            resume=resume,
            quality=quality,
            concurrency=concurrency,
            mode=mode,
            trace_runtime=trace_runtime,
            hybrid_manim=hybrid_manim,
            prepare_only=prepare_only,
        )
    )


if __name__ == "__main__":
    cli()
