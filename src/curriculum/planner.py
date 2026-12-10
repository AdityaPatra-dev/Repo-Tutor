"""
RepoTutor Curriculum — Planner & Prerequisite Injector
----------------------------------------------------
Adapts PocketFlow's IdentifyAbstractions -> AnalyzeRelationships -> DetermineOrder -> WriteChapters
into a structured CoursePlan with:
- Real Tree-sitter + NetworkX graph edges from RepoKnowledgeBase
- Just-in-Time Prerequisite Injector (60-90s Manim primers for unfamiliar stack items)
- "How to Contribute" finale (from repo-tutor grounding rules)
- Deterministic offline fallback if no LLM API key is configured
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from pathlib import Path
from typing import Optional

from src.config import (
    ChapterPlan,
    CoursePlan,
    EvidenceRef,
    RepoKnowledgeBase,
    SceneSpec,
    SymbolInfo,
)
from src.curriculum.grounding import CONTRIBUTE_SCENE_TEMPLATE, TEACHING_SYSTEM_PROMPT

BASE_LANGUAGES = {"Python", "Typescript", "Javascript", "Go", "Rust", "Java"}


def _read_lines(repo_dir: Path, rel_path: str, start: int, end: int) -> str:
    full = repo_dir / rel_path
    if not full.is_file():
        return ""
    lines = full.read_text(encoding="utf-8", errors="replace").splitlines()
    s = max(1, start) - 1
    e = min(len(lines), end)
    return "\n".join(lines[s:e])


def _inject_prerequisites(chapters: list[ChapterPlan], kb: RepoKnowledgeBase) -> list[ChapterPlan]:
    """Insert a 60-90s Manim primer before the first chapter if non-base frameworks are used."""
    frameworks = [t for t in kb.tech_stack if t not in BASE_LANGUAGES]
    if not frameworks or not chapters:
        return chapters

    primer_techs = frameworks[:3]
    tech_list = ", ".join(primer_techs)
    primer_scene = SceneSpec(
        scene_id="ch01_s00_prereq",
        chapter_id=chapters[0].chapter_id,
        title=f"Quick Primer: {tech_list}",
        learning_objective=f"Understand the core role of {tech_list} in {kb.project_name} before reading the code.",
        renderer="manim",
        scene_kind="prerequisite_primer",
        narration_script=(
            f"Before we dive into {kb.project_name}'s source files, let's build quick mental models for "
            f"{tech_list}. We only need the specific pieces this repository actually uses—not the entire ecosystem."
        ),
        evidence=[],
        visual_brief={
            "style": "zacharyllm_manim",
            "concepts": primer_techs,
            "diagram_type": "concept_blocks",
            "target_duration_sec": 65,
        },
    )
    chapters[0].prerequisites = primer_techs
    chapters[0].scenes.insert(0, primer_scene)
    return chapters


def _build_contribute_chapter(kb: RepoKnowledgeBase, order: int) -> ChapterPlan:
    setup_text = (
        f"run `{kb.setup_commands[0]}`"
        if kb.setup_commands
        else "check the repository README for environment setup"
    )
    test_text = (
        f"You can verify changes using `{kb.test_commands[0]}` (documented, not run)."
        if kb.test_commands
        else "Look for test files in the repository to verify any changes."
    )
    entry = kb.entry_points[0] if kb.entry_points else (kb.files[0].path if kb.files else "README.md")
    narration = CONTRIBUTE_SCENE_TEMPLATE.format(
        project_name=kb.project_name,
        setup_text=setup_text,
        test_text=test_text,
        entry_text=entry,
    ).strip()

    ev: list[EvidenceRef] = []
    if kb.entry_points:
        ev.append(EvidenceRef(file_path=kb.entry_points[0], start_line=1, end_line=25))

    return ChapterPlan(
        chapter_id=f"ch{order:02d}_contribute",
        order=order,
        title="How to Run, Test & Contribute",
        summary=f"Practical onboarding guide for {kb.project_name}.",
        scenes=[
            SceneSpec(
                scene_id=f"ch{order:02d}_s01_contribute",
                chapter_id=f"ch{order:02d}_contribute",
                title="Setup, Tests & Where to Start",
                learning_objective=f"Know how to set up {kb.project_name}, run tests, and pick a safe first change.",
                renderer="remotion_code",
                scene_kind="contribute",
                narration_script=narration,
                evidence=ev,
                visual_brief={
                    "mode": "terminal_and_code",
                    "setup_commands": kb.setup_commands,
                    "test_commands": kb.test_commands,
                    "entry_points": kb.entry_points,
                },
            )
        ],
    )


def _build_deterministic_plan(kb: RepoKnowledgeBase, repo_dir: Path, max_chapters: int) -> CoursePlan:
    """Build a complete, evidence-grounded CoursePlan without requiring an LLM call."""
    chapters: list[ChapterPlan] = []

    # Chapter 1: Big Picture & Architecture (Manim)
    ch1_ev: list[EvidenceRef] = []
    for ep in kb.entry_points[:2]:
        ch1_ev.append(EvidenceRef(file_path=ep, start_line=1, end_line=25))

    ch1 = ChapterPlan(
        chapter_id="ch01_overview",
        order=1,
        title=f"Big Picture & Architecture of {kb.project_name}",
        summary=f"Purpose, entry points, and how the core modules of {kb.project_name} connect.",
        scenes=[
            SceneSpec(
                scene_id="ch01_s01_overview",
                chapter_id="ch01_overview",
                title=f"What {kb.project_name} Does & System Map",
                learning_objective=f"Understand the high-level architecture of {kb.project_name}.",
                renderer="manim",
                scene_kind="architecture",
                narration_script=(
                    f"Welcome to {kb.project_name}. In this course, we'll trace how the codebase works "
                    f"from its entry points ({', '.join(kb.entry_points[:3]) or 'core modules'}) through its "
                    f"most central components. Notice how the modules depend on each other in a clear layered flow."
                ),
                evidence=ch1_ev,
                visual_brief={
                    "style": "zacharyllm_manim",
                    "diagram_type": "architecture_graph",
                    "nodes": kb.entry_points[:5] or [f.path for f in kb.files[:5]],
                    "edges": kb.graph_edges[:10],
                },
            )
        ],
    )
    chapters.append(ch1)

    # Group top PageRank symbols by file for code walkthrough chapters
    seen_files: list[str] = []
    symbols_by_file: dict[str, list[SymbolInfo]] = {}
    for sym in kb.top_symbols:
        if sym.file_path not in symbols_by_file:
            seen_files.append(sym.file_path)
            symbols_by_file[sym.file_path] = []
        symbols_by_file[sym.file_path].append(sym)

    budget = max(1, max_chapters - 2)
    for idx, fpath in enumerate(seen_files[:budget], start=2):
        syms = symbols_by_file[fpath][:2]
        ch_id = f"ch{idx:02d}_{Path(fpath).stem}"
        scenes: list[SceneSpec] = []
        for s_idx, sym in enumerate(syms, start=1):
            scenes.append(
                SceneSpec(
                    scene_id=f"{ch_id}_s{s_idx:02d}_{sym.name}",
                    chapter_id=ch_id,
                    title=f"Walking Through {sym.name}",
                    learning_objective=f"Understand how {sym.kind} `{sym.name}` works in `{fpath}`.",
                    renderer="remotion_code",
                    scene_kind="code_walkthrough",
                    narration_script=(
                        f"Let's inspect {sym.kind} {sym.name} in {fpath}, lines {sym.start_line} to {sym.end_line}. "
                        f"Static analysis ranks this among the most connected symbols in {kb.project_name}."
                    ),
                    evidence=[
                        EvidenceRef(
                            file_path=fpath,
                            start_line=sym.start_line,
                            end_line=min(sym.end_line, sym.start_line + 35),
                            symbol_name=sym.name,
                            verified_static=True,
                        )
                    ],
                    visual_brief={
                        "mode": "code_editor",
                        "file_path": fpath,
                        "highlight_lines": [sym.start_line, min(sym.end_line, sym.start_line + 12)],
                    },
                )
            )
        chapters.append(
            ChapterPlan(
                chapter_id=ch_id,
                order=idx,
                title=f"Core Module: {fpath}",
                summary=f"Detailed code walkthrough of {fpath} and its key symbols.",
                scenes=scenes,
            )
        )

    chapters = _inject_prerequisites(chapters, kb)
    chapters.append(_build_contribute_chapter(kb, order=len(chapters) + 1))

    return CoursePlan(
        repo_url=kb.repo_url,
        commit_sha=kb.commit_sha,
        project_name=kb.project_name,
        title=f"{kb.project_name}: Guided Codebase Walkthrough",
        chapters=chapters,
    )


async def _enrich_with_llm(plan: CoursePlan, kb: RepoKnowledgeBase, repo_dir: Path) -> CoursePlan:
    """Use the configured FreeLLM API to enrich narration scripts with deeper intuition."""
    from src.llm.client import simple_prompt

    for ch in plan.chapters:
        for scene in ch.scenes:
            if scene.scene_kind == "contribute":
                continue
            snippets = []
            for ev in scene.evidence[:2]:
                code = _read_lines(repo_dir, ev.file_path, ev.start_line, ev.end_line)
                if code:
                    snippets.append(f"# {ev.file_path}:{ev.start_line}-{ev.end_line}\n{code}")

            prompt = (
                f"Project: {kb.project_name} (stack: {', '.join(kb.tech_stack)})\n"
                f"Chapter: {ch.title}\n"
                f"Scene: {scene.title} (renderer: {scene.renderer})\n"
                f"Objective: {scene.learning_objective}\n"
                f"Code Evidence:\n" + ("\n\n".join(snippets) if snippets else "(conceptual overview)") + "\n\n"
                "Write a crisp, engaging 3-4 sentence spoken narration script in ZacharyLLM style "
                "(intuition first, plain English, grounded strictly in the code shown). "
                "Return ONLY the spoken narration text, no markdown or headings."
            )
            try:
                text = await simple_prompt(prompt, system=TEACHING_SYSTEM_PROMPT, temperature=0.4)
                cleaned = re.sub(r"\s+", " ", text).strip()
                if len(cleaned) > 30:
                    scene.narration_script = cleaned
            except Exception:
                # Keep deterministic narration on any API error/timeout
                pass
    return plan


def build_course_plan(
    kb: RepoKnowledgeBase,
    repo_dir: Path,
    output_dir: str | Path = "output",
    max_chapters: int = 4,
    use_llm: bool = True,
) -> CoursePlan:
    """Generate and save `output/<project_name>/course_plan.json`."""
    plan = _build_deterministic_plan(kb, repo_dir, max_chapters=max_chapters)

    has_key = bool(os.getenv("LLM_API_KEY") or os.getenv("LLM_BASE_URL"))
    if use_llm and has_key:
        plan = asyncio.run(_enrich_with_llm(plan, kb, repo_dir))

    out_path = Path(output_dir) / kb.project_name / "course_plan.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(plan.model_dump_json(indent=2), encoding="utf-8")
    return plan
