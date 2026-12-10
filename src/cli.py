"""
RepoTutor CLI
-------------
End-to-end entrypoint: `python -m src.cli generate <repo_url_or_path>`
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import typer
from rich.console import Console

from src.audio.tts_engine import synthesize_course_audio
from src.composer.html_companion import generate_companion_site
from src.composer.video_composer import compose_course_video
from src.curriculum.planner import build_course_plan
from src.curriculum.validator import validate_course_plan
from src.ingest.pipeline import build_knowledge_base
from src.renderers.manim_engine.engine import render_all_manim_scenes
from src.renderers.remotion_bridge import render_remotion_scene

cli = typer.Typer(help="RepoTutor: Turn GitHub repositories into animated learning courses.")
console = Console()


async def _run_pipeline(
    repo_url_or_path: str,
    output_dir: Path,
    max_chapters: int = 4,
    skip_vlm: bool = False,
    no_llm: bool = False,
) -> None:
    # Phase 2: Deterministic Ingestion & Code Graph
    console.print("[bold cyan]Phase 2:[/bold cyan] Ingesting repository & building code graph...")
    kb = build_knowledge_base(repo_url_or_path, output_dir=output_dir)
    project_out = output_dir / kb.project_name
    repo_dir = (
        project_out / "repo"
        if repo_url_or_path.startswith(("http://", "https://", "git@"))
        else Path(repo_url_or_path).resolve()
    )

    # Phase 3: Curriculum Planning & Evidence Validation
    console.print("[bold cyan]Phase 3:[/bold cyan] Planning curriculum & validating evidence...")
    plan = build_course_plan(
        kb,
        repo_dir,
        output_dir=output_dir,
        max_chapters=max_chapters,
        use_llm=not no_llm,
    )
    report = validate_course_plan(plan, repo_dir)
    console.print(
        f"  Evidence check: {report.verified_count}/{report.total_refs} verified "
        f"(passed={report.passed})"
    )

    # Phase 4: Edge TTS Narration & Timing Sync
    console.print("[bold cyan]Phase 4:[/bold cyan] Synthesizing Edge TTS narration...")
    plan = await synthesize_course_audio(plan, output_dir)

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
) -> None:
    """Generate a RepoTutor course for a repository."""
    asyncio.run(
        _run_pipeline(
            repo_url_or_path=repo_url_or_path,
            output_dir=output_dir,
            max_chapters=max_chapters,
            skip_vlm=skip_vlm,
            no_llm=no_llm,
        )
    )


if __name__ == "__main__":
    cli()
