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

import ast
import asyncio
import json
import os
import re
from pathlib import Path
from typing import Any, Optional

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


_GITHUB_LANG_COLORS: dict[str, str] = {
    "Python": "#3572A5",
    "JavaScript": "#f1e05a",
    "TypeScript": "#3178c6",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "SCSS": "#c6538c",
    "Kotlin": "#A97BFF",
    "Java": "#b07219",
    "Shell": "#89e051",
    "Dockerfile": "#384d54",
    "Go": "#00ADD8",
    "Rust": "#dea584",
    "C++": "#f34b7d",
    "C": "#555555",
    "Ruby": "#701516",
    "PHP": "#4F5D95",
    "Swift": "#F05138",
    "Dart": "#00B4AB",
    "Vue": "#41b883",
    "Svelte": "#ff3e00",
    "SQL": "#e38c00",
    "Batchfile": "#C1F12E",
    "PowerShell": "#012456",
    "Other": "#8b949e",
}

_EXT_TO_GITHUB_LANG: dict[str, str] = {
    ".py": "Python",
    ".js": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".html": "HTML",
    ".htm": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".java": "Java",
    ".sh": "Shell",
    ".bash": "Shell",
    ".zsh": "Shell",
    ".go": "Go",
    ".rs": "Rust",
    ".cpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".hpp": "C++",
    ".c": "C",
    ".h": "C",
    ".rb": "Ruby",
    ".php": "PHP",
    ".swift": "Swift",
    ".dart": "Dart",
    ".vue": "Vue",
    ".svelte": "Svelte",
    ".sql": "SQL",
    ".bat": "Batchfile",
    ".ps1": "PowerShell",
}

_SKIP_LANG_DIRS = {".git", "node_modules", ".venv", "venv", "dist", "build", "__pycache__", ".gradle"}


def _compute_language_breakdown(
    kb: RepoKnowledgeBase,
    repo_dir: Path | None = None,
) -> list[dict]:
    """Compute GitHub-style language percentages by byte count (API if available, else local Linguist-like scan)."""
    lang_bytes: dict[str, int] = {}

    # 1. Try GitHub /languages API for exact Linguist breakdown when repo_url is GitHub
    if kb.repo_url and "github.com/" in kb.repo_url:
        try:
            import json as _json
            import urllib.request

            parts = kb.repo_url.rstrip("/").split("github.com/", 1)[1].split("/")
            if len(parts) >= 2:
                owner, repo = parts[0], parts[1].removesuffix(".git")
                req = urllib.request.Request(
                    f"https://api.github.com/repos/{owner}/{repo}/languages",
                    headers={"User-Agent": "RepoTutor/1.0", "Accept": "application/vnd.github+json"},
                )
                with urllib.request.urlopen(req, timeout=3) as resp:
                    if resp.status == 200:
                        data = _json.loads(resp.read().decode("utf-8"))
                        if isinstance(data, dict) and data:
                            lang_bytes = {str(k): int(v) for k, v in data.items() if int(v) > 0}
        except Exception:
            pass

    # 2. Local byte-count scan of repo_dir (matches GitHub Linguist byte weighting)
    if not lang_bytes and repo_dir is not None and repo_dir.is_dir():
        for p in repo_dir.rglob("*"):
            if not p.is_file():
                continue
            if any(part in _SKIP_LANG_DIRS for part in p.parts):
                continue
            name_low = p.name.lower()
            if name_low == "dockerfile" or name_low.startswith("dockerfile."):
                lang = "Dockerfile"
            else:
                lang = _EXT_TO_GITHUB_LANG.get(p.suffix.lower(), "")
            if lang:
                try:
                    sz = p.stat().st_size
                except OSError:
                    sz = 0
                if sz > 0:
                    lang_bytes[lang] = lang_bytes.get(lang, 0) + sz

    # 3. Fallback to kb.files if repo_dir wasn't available
    if not lang_bytes:
        for f in kb.files:
            raw = (f.language or "").strip()
            if not raw or raw.lower() in ("text", "markdown", "yaml", "json"):
                continue
            name = "JavaScript" if raw.lower() == "javascript" else (
                "TypeScript" if raw.lower() == "typescript" else raw.capitalize()
            )
            weight = max(1, f.size_bytes or f.line_count or 1)
            lang_bytes[name] = lang_bytes.get(name, 0) + weight

    total = sum(lang_bytes.values()) or 1
    ranked = sorted(lang_bytes.items(), key=lambda kv: -kv[1])
    top = ranked[:6]
    rest_bytes = sum(v for _, v in ranked[6:])
    result = [
        {
            "name": name,
            "percent": round(cnt * 100.0 / total, 1),
            "color": _GITHUB_LANG_COLORS.get(name, "#8b949e"),
        }
        for name, cnt in top
        if round(cnt * 100.0 / total, 1) > 0
    ]
    if rest_bytes > 0 and round(rest_bytes * 100.0 / total, 1) > 0:
        result.append({
            "name": "Other",
            "percent": round(rest_bytes * 100.0 / total, 1),
            "color": _GITHUB_LANG_COLORS["Other"],
        })
    return result


def _inject_prerequisites(
    chapters: list[ChapterPlan],
    kb: RepoKnowledgeBase,
    repo_dir: Path | None = None,
) -> list[ChapterPlan]:
    """Insert a Whole-Repo Overview & File Tree scene as the first scene of Chapter 1 (idempotent)."""
    if not chapters:
        return chapters
    if any(s.scene_id == "ch01_s00_repo_overview" for s in chapters[0].scenes):
        return chapters

    # Build hierarchical tree (depth=0 for root files/folders, depth=1 for representative files inside folders)
    ep_set = set(kb.entry_points)
    root_files = []
    dir_children: dict[str, list] = {}
    for f in kb.files:
        if f.path.startswith("."):
            continue
        if "/" in f.path:
            top = f.path.split("/")[0]
            dir_children.setdefault(top, []).append(f)
        else:
            root_files.append(f)

    # Sort root entry points first, then other code files, then docs
    def _root_prio(f) -> tuple[int, str]:
        if f.path in ep_set:
            return (0, f.path)
        if f.path.lower().startswith("readme"):
            return (2, f.path)
        if f.path.lower() in ("requirements.txt", "pyproject.toml", "package.json"):
            return (3, f.path)
        if f.path.endswith(".md") or f.path == "LICENSE":
            return (5, f.path)
        return (1, f.path)

    top_entries: list[dict] = []
    spoken_parts: list[str] = []

    from src.assets.library import resolve_icon_data_uri

    def _file_icon_and_tag(f) -> tuple[str, str, str]:
        p = f.path.lower()
        if "docker" in p:
            return ("server", "DOCKER", resolve_icon_data_uri("docker"))
        if p.endswith(".py"):
            return ("cpu" if f.path in ep_set else "file", "PY", resolve_icon_data_uri("python"))
        if p.endswith((".js", ".ts", ".tsx", ".jsx")):
            return ("api", "JS", resolve_icon_data_uri("javascript"))
        if p.endswith(".java"):
            return ("module", "JAVA", resolve_icon_data_uri("java"))
        if p.endswith((".sh", ".ps1")):
            return ("terminal", "SHELL", resolve_icon_data_uri("bash"))
        if p.endswith(".md"):
            return ("file", "MD", resolve_icon_data_uri("markdown"))
        return ("file", f.language.upper()[:6] if f.language and f.language != "text" else "FILE", resolve_icon_data_uri(f.language or "code"))

    for f in sorted(root_files, key=_root_prio)[:4]:
        role = "Main entry point" if f.path in ep_set else ("Documentation" if f.path.lower().startswith("readme") else f"{f.language} file")
        f_kind, f_tag, f_icon = _file_icon_and_tag(f)
        top_entries.append({"path": f.path, "role": role, "kind": f_kind, "langTag": f_tag, "iconUri": f_icon, "depth": 0, "children": []})
        spoken_parts.append(f"{f.path} ({role.lower()})")

    for d_name, children in sorted(dir_children.items(), key=lambda kv: -len(kv[1]))[:4]:
        langs = sorted({c.language for c in children if c.language != "text"})[:2]
        lang_note = ", ".join(langs) if langs else f"{len(children)} files"
        dir_role = f"{len(children)} files ({lang_note})"
        d_tag = langs[0].upper()[:6] if langs else "DIR"
        d_icon = resolve_icon_data_uri(langs[0]) if langs else ""
        # Include up to 6 real files inside this folder (code/entry files first)
        rep = sorted(
            children,
            key=lambda c: (0 if c.path in ep_set else (1 if c.language != "text" else 2), len(c.path)),
        )[:6]
        child_dicts = []
        for child in rep:
            rel = child.path[len(d_name) + 1 :]
            c_role = "Entry script" if child.path in ep_set else f"{child.language} file"
            c_kind, c_tag, c_icon = _file_icon_and_tag(child)
            child_dicts.append({"path": rel, "role": c_role, "kind": c_kind, "langTag": c_tag, "iconUri": c_icon, "depth": 1})
        top_entries.append({"path": f"{d_name}/", "role": dir_role, "kind": "folder", "langTag": d_tag, "iconUri": d_icon, "depth": 0, "children": child_dicts})
        spoken_parts.append(f"the {d_name} folder with {len(children)} files")

    tech_stack_icons = [
        {"name": t, "iconUri": resolve_icon_data_uri(t)}
        for t in (kb.tech_stack or [])[:6]
    ]

    # Compute GitHub-style language percentages from byte counts
    language_breakdown = _compute_language_breakdown(kb, repo_dir=repo_dir)
    spoken_items = ", ".join(spoken_parts)
    tech_desc = ", ".join(kb.tech_stack[:4]) if kb.tech_stack else "source modules"
    ev = [EvidenceRef(file_path=ep, start_line=1, end_line=25) for ep in kb.entry_points[:2]]

    intro_scene = SceneSpec(
        scene_id="ch01_s00_repo_overview",
        chapter_id=chapters[0].chapter_id,
        title=f"{kb.project_name}: Whole Repository Tour",
        learning_objective=f"See the repository layout, key files, and what lives inside each folder of {kb.project_name}.",
        renderer="remotion_code",
        scene_kind="overview",
        narration_script=(
            f"Welcome to {kb.project_name}, built with {tech_desc}. "
            f"Let's walk through the repository tree: {spoken_items}. "
            f"Now let's see how these pieces connect and open the core files one by one."
        ),
        evidence=ev,
        visual_brief={
            "style": "remotion_code",
            "repo_url": kb.repo_url,
            "tech_stack": kb.tech_stack,
            "tech_stack_icons": tech_stack_icons,
            "language_breakdown": language_breakdown,
            "setup_commands": kb.setup_commands,
            "tree_items": top_entries,
        },
    )
    chapters[0].scenes.insert(0, intro_scene)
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
                    "style": "remotion_code",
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
                renderer="remotion_code",
                scene_kind="architecture",
                narration_script=(
                    f"Welcome to {kb.project_name}. In this course, we'll trace how the codebase works "
                    f"from its entry points ({', '.join(kb.entry_points[:3]) or 'core modules'}) through its "
                    f"most central components. Notice how the modules depend on each other in a clear layered flow."
                ),
                evidence=ch1_ev,
                visual_brief={
                    "style": "remocn",
                    "remocn_preset": "flow-builder",
                    "diagram_type": "architecture_graph",
                    "nodes": kb.entry_points[:5] or [f.path for f in kb.files[:5]],
                    "edges": kb.graph_edges[:10],
                },
            )
        ],
    )
    chapters.append(ch1)

    journey_ch = _build_feature_journey_chapter(kb, order=2)
    if journey_ch is not None:
        chapters.append(journey_ch)

    # Group top PageRank symbols by file for code walkthrough chapters
    seen_files: list[str] = []
    symbols_by_file: dict[str, list[SymbolInfo]] = {}
    for sym in kb.top_symbols:
        if sym.file_path not in symbols_by_file:
            seen_files.append(sym.file_path)
            symbols_by_file[sym.file_path] = []
        symbols_by_file[sym.file_path].append(sym)

    budget = max(1, max_chapters - 2)
    start_order = len(chapters) + 1
    for idx, fpath in enumerate(seen_files[:budget], start=start_order):
        syms = symbols_by_file[fpath][:2]
        ch_id = f"ch{idx:02d}_{Path(fpath).stem}"
        scenes: list[SceneSpec] = []

        # Selective per-file flow diagram for high-centrality / multi-symbol files
        file_edges = [
            e for e in (kb.graph_edges or [])
            if len(e) >= 2 and (Path(fpath).name in str(e[0]) or Path(fpath).name in str(e[1]) or fpath in (str(e[0]), str(e[1])))
        ]
        if len(syms) >= 2 or len(file_edges) >= 2:
            flow_nodes = list(dict.fromkeys([Path(fpath).name] + [s.name for s in syms] + [str(e[1]) for e in file_edges[:3]]))[:6]
            flow_edges = [[Path(fpath).name, s.name, "defines"] for s in syms] + [list(e[:3]) for e in file_edges[:3]]
            scenes.append(
                SceneSpec(
                    scene_id=f"{ch_id}_s00_flow",
                    chapter_id=ch_id,
                    title=f"Module Flow: {Path(fpath).name}",
                    learning_objective=f"See how symbols in `{fpath}` connect to neighboring modules.",
                    renderer="remotion_code",
                    scene_kind="architecture",
                    narration_script=(
                        f"Before reading {fpath} line by line, notice how its key components "
                        f"({', '.join(s.name for s in syms) or Path(fpath).name}) interact within the module."
                    ),
                    evidence=[
                        EvidenceRef(
                            file_path=fpath,
                            start_line=1,
                            end_line=max(10, syms[0].end_line if syms else 25),
                            verified_static=True,
                        )
                    ],
                    visual_brief={
                        "style": "remocn",
                        "diagram_type": "file_flow",
                        "nodes": flow_nodes,
                        "edges": flow_edges,
                    },
                )
            )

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
                        "style": "remotion_code",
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
                scenes=scenes or [],
            )
        )

    chapters = _inject_prerequisites(chapters, kb, repo_dir=repo_dir)
    chapters.append(_build_contribute_chapter(kb, order=len(chapters) + 1))

    return CoursePlan(
        repo_url=kb.repo_url,
        commit_sha=kb.commit_sha,
        project_name=kb.project_name,
        title=f"{kb.project_name}: Guided Codebase Walkthrough",
        chapters=chapters,
    )


async def _plan_chapters_with_llm(kb: RepoKnowledgeBase, repo_dir: Path, max_chapters: int) -> CoursePlan:
    """Use the configured FreeLLM API to group top symbols into conceptual chapters with rich visual briefs."""
    from src.llm.client import simple_prompt

    # Create context for LLM about the repository structure
    context = {
        "project_name": kb.project_name,
        "tech_stack": kb.tech_stack,
        "top_symbols": [
            {
                "name": s.name,
                "kind": s.kind,
                "file_path": s.file_path,
                "start_line": s.start_line,
                "end_line": s.end_line,
                "pagerank_score": s.pagerank_score,
                "calls": s.calls[:4],
            }
            for s in kb.top_symbols
        ],
        "graph_edges": kb.graph_edges[:20],  # Limit to top edges for context
        "entry_points": kb.entry_points[:5],
        "setup_commands": kb.setup_commands[:2],
        "test_commands": kb.test_commands[:2],
    }

    # Construct the LLM prompt for chapter planning
    prompt = f"""
You are an expert curriculum designer creating structured educational chapters for a codebase walkthrough.

Repository Context:
- Project: {context["project_name"]}
- Tech Stack: {', '.join(context["tech_stack"])}
- Top Symbols ({len(context["top_symbols"])}): {[s["name"] for s in context["top_symbols"]]}
- Key Dependencies: {len(context["graph_edges"])} connections between symbols
- Entry Points: {[ep if isinstance(ep, str) else ep.path for ep in context["entry_points"]]}
- Setup Commands: {context["setup_commands"]}
- Test Commands: {context["test_commands"]}

Your Task:
Organize these repository elements into {max_chapters} conceptual chapters that flow from big-picture understanding to practical contribution. Each chapter should contain 1-3 scenes with rich visual briefs.

Chapter Order (required):
1. Big Picture & Architecture (overview chapter)
2. Core Abstractions (key concepts and design patterns)
3. Data Flow & Interactions (how components communicate)
4. How to Contribute (practical onboarding)

For each chapter, create:
- A meaningful title and summary
- 1-3 scenes with SceneSpec objects containing:
  * scene_id: format "chXX_sY_scene_name" where chXX is chapter number (padded), sY is scene number
  * title: Descriptive title for the scene
  * learning_objective: Clear learning goal
  * renderer: "manim", "remotion_code", or "terminal_and_code"
  * scene_kind: "architecture", "code_walkthrough", "prerequisite_primer", or "contribute"
  * narration_script: Engaging script that explains what's being shown (3-4 sentences)
  * evidence: List of EvidenceRef objects (file_path, start_line, end_line, symbol_name)
  * visual_brief: Dictionary with these fields:
    - style: "zacharyllm_manim" or "minimal"
    - diagram_type: "architecture_graph", "concept_blocks", "code_flow", or "code_editor"
    - nodes: List of node names for graphs (if diagram_type contains "graph" or "blocks")
    - edges: List of edge names connecting nodes (if diagram_type contains "graph")
    - concepts: List of concepts being taught (for concept_blocks)
    - highlight_lines: List of line numbers to emphasize (for code_editor)
    - mode: "code_editor", "terminal_and_code", or None (for manim)
    - file_path: Path to source file (for code_editor)
    - setup_commands: List of setup commands (for terminal_and_code)
    - test_commands: List of test commands (for terminal_and_code)
    - entry_points: List of entry point files (for contribute)

Focus on educational value and clear progression. Each scene should be a complete learning unit that builds on the previous one.

Return ONLY a JSON array of Chapter objects with this exact structure:
[
  {{
    "chapter_id": "ch01_overview",
    "order": 1,
    "title": "Chapter Title",
    "summary": "Brief chapter summary",
    "scenes": [
      {{
        "scene_id": "ch01_s01_overview",
        "chapter_id": "ch01_overview",
        "title": "Scene Title",
        "learning_objective": "What students will learn",
        "renderer": "manim",
        "scene_kind": "architecture",
        "narration_script": "Engaging script explaining what's shown",
        "evidence": [{{"file_path": "path/to/file.py", "start_line": 1, "end_line": 50, "symbol_name": "symbol_name"}}],
        "visual_brief": {{"style": "zacharyllm_manim", "diagram_type": "architecture_graph", "nodes": [...], "edges": [...]}}
      }}
    ]
  }}
]

Use meaningful, descriptive names for all fields. No additional commentary or explanation outside the JSON.
"""

    try:
        # Use simple_prompt to get the chapter plan
        response = await simple_prompt(
            prompt,
            system="You are an expert curriculum designer creating educational chapters. Return valid JSON only.",
            temperature=0.3,
        )

        # Parse the JSON response
        try:
            chapters_data = json.loads(response)
        except json.JSONDecodeError:
            # Try to extract JSON from markdown code blocks if present
            if "```json" in response:
                json_text = response.split("```json")[1].split("```")[0].strip()
                chapters_data = json.loads(json_text)
            elif "```" in response:
                json_text = response.split("```")[1].split("```")[0].strip()
                chapters_data = json.loads(json_text)
            else:
                raise ValueError("Response is not valid JSON")

        # Convert JSON to ChapterPlan objects
        chapters: list[ChapterPlan] = []
        for ch_data in chapters_data:
            scenes: list[SceneSpec] = []
            for scene_data in ch_data["scenes"]:
                # Convert evidence refs to EvidenceRef objects
                evidence: list[EvidenceRef] = []
                for ev_data in scene_data.get("evidence", []):
                    evidence.append(EvidenceRef(
                        file_path=ev_data["file_path"],
                        start_line=ev_data["start_line"],
                        end_line=ev_data["end_line"],
                        symbol_name=ev_data.get("symbol_name"),
                        verified_static=True
                    ))

                vb = dict(scene_data.get("visual_brief") or {})
                vb.setdefault(
                    "style",
                    "zacharyllm_manim" if scene_data["renderer"] == "manim" else "remotion_code",
                )

                scenes.append(SceneSpec(
                    scene_id=scene_data["scene_id"],
                    chapter_id=scene_data["chapter_id"],
                    title=scene_data["title"],
                    learning_objective=scene_data["learning_objective"],
                    renderer=scene_data["renderer"],
                    scene_kind=scene_data["scene_kind"],
                    narration_script=scene_data["narration_script"],
                    evidence=evidence,
                    visual_brief=vb,
                ))

            chapters.append(ChapterPlan(
                chapter_id=ch_data.get("chapter_id", f"ch{idx:02d}_unknown"),
                order=ch_data.get("order", idx),
                title=ch_data.get("title", f"Chapter {idx}"),
                summary=ch_data.get("summary", "No summary provided"),
                scenes=scenes or [],
            ))

        # Create CoursePlan and inject prerequisites
        course_plan = CoursePlan(
            repo_url=kb.repo_url,
            commit_sha=kb.commit_sha,
            project_name=kb.project_name,
            title=f"{kb.project_name}: Guided Codebase Walkthrough",
            chapters=chapters,
        )

        course_plan.chapters = _inject_prerequisites(course_plan.chapters, kb)
        course_plan.chapters.append(_build_contribute_chapter(kb, order=len(course_plan.chapters) + 1))

        return course_plan

    except Exception as e:
        # Fallback to deterministic plan on any error
        return _build_deterministic_plan(kb, repo_dir, max_chapters)
async def _enrich_with_llm(plan: CoursePlan, kb: RepoKnowledgeBase, repo_dir: Path) -> CoursePlan:
    """Use the configured FreeLLM API to enrich narration scripts with deeper intuition."""
    from src.llm.client import simple_prompt

    for ch in plan.chapters:
        for scene in ch.scenes:
            if scene.scene_kind in ("contribute", "overview"):
                continue
            snippets = []
            for ev in scene.evidence[:2]:
                code = _read_lines(repo_dir, ev.file_path, ev.start_line, ev.end_line)
                if code:
                    snippets.append(f"# {ev.file_path}:{ev.start_line}-{ev.end_line}\n{code}")
            if not snippets:
                continue

            prompt = (
                f"Project: {kb.project_name} (stack: {', '.join(kb.tech_stack)})\n"
                f"Chapter: {ch.title}\n"
                f"Scene: {scene.title} (renderer: {scene.renderer})\n"
                f"Objective: {scene.learning_objective}\n"
                f"Code Evidence:\n" + "\n\n".join(snippets) + "\n\n"
                "Write a crisp, engaging 3-4 sentence spoken narration script in ZacharyLLM style "
                "(intuition first, plain English, grounded strictly in the code shown). "
                "Return ONLY the spoken narration text, no markdown or headings."
            )
            try:
                text = await simple_prompt(prompt, system=TEACHING_SYSTEM_PROMPT, temperature=0.4)
                cleaned = re.sub(r"\s+", " ", text).strip()
                lowered = cleaned.lower()
                is_refusal = any(
                    marker in lowered
                    for marker in ("i'm sorry", "i’m sorry", "without seeing", "cannot craft", "can't craft", "can’t craft")
                )
                if len(cleaned) > 30 and not is_refusal:
                    scene.narration_script = cleaned
            except Exception:
                # Keep deterministic narration on any API error/timeout
                pass
    return plan


def _run_coro(coro):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    import concurrent.futures
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
        return ex.submit(asyncio.run, coro).result()


_CODE_EXTS = {
    ".py", ".ts", ".tsx", ".js", ".jsx", ".rs", ".go", ".java", ".kt", ".dart",
    ".c", ".cpp", ".h", ".hpp", ".cs", ".rb", ".php", ".swift", ".vue", ".svelte",
}

_SKIP_EXTS = {
    ".md", ".markdown", ".mdx", ".txt", ".rst", ".adoc",
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".rtf",
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico", ".svg", ".tiff",
    ".mp3", ".wav", ".ogg", ".flac", ".aac", ".mp4", ".mov", ".avi", ".mkv", ".webm",
    ".ttf", ".otf", ".woff", ".woff2", ".eot",
    ".zip", ".tar", ".gz", ".bz2", ".xz", ".7z", ".rar", ".whl", ".jar", ".apk", ".ipa",
    ".exe", ".dll", ".so", ".dylib", ".bin", ".o", ".a", ".pyc", ".pyo", ".wasm",
    ".lock", ".db", ".sqlite", ".sqlite3", ".parquet", ".pickle", ".pkl", ".csv", ".tsv",
    ".log", ".map", ".icns", ".storyboard", ".xib", ".pbxproj", ".plist",
}

_SKIP_FILENAMES = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "pubspec.lock",
    "poetry.lock", "cargo.lock", "license", "license.txt", "license.md",
}


def _build_feature_journey_chapter(kb: RepoKnowledgeBase, order: int = 2) -> Optional[ChapterPlan]:
    """Build a cross-file Feature Journey chapter tracing entry points through graph edges."""
    if not kb.graph_edges:
        return None
    journey_nodes = list(dict.fromkeys(
        (kb.entry_points[:2] + [str(e[0]) for e in kb.graph_edges[:5]] + [str(e[1]) for e in kb.graph_edges[:5]])
    ))[:6]
    ev_refs = [
        EvidenceRef(file_path=f, start_line=1, end_line=40, verified_static=True)
        for f in (kb.entry_points[:2] or [f.path for f in kb.files[:2]])
    ]
    return ChapterPlan(
        chapter_id="ch02_feature_journey",
        order=order,
        title=f"End-to-End Feature Journey in {kb.project_name}",
        summary="How a live request or data flow travels across modules from entry point to output.",
        scenes=[
            SceneSpec(
                scene_id="ch02_s01_feature_journey",
                chapter_id="ch02_feature_journey",
                title=f"Cross-File Execution Flow",
                learning_objective=f"Trace how {', '.join(journey_nodes[:4])} collaborate at runtime.",
                renderer="remotion_code",
                scene_kind="data_flow",
                narration_script=(
                    f"Let's trace an end-to-end journey through {kb.project_name}, "
                    f"starting at {journey_nodes[0]} and flowing across {', '.join(journey_nodes[1:4])}."
                ),
                evidence=ev_refs,
                visual_brief={
                    "style": "remocn",
                    "diagram_type": "feature_journey",
                    "nodes": journey_nodes,
                    "edges": kb.graph_edges[:10],
                },
            )
        ],
    )


def _ast_chunk_ranges(source_text: str, file_path: str = "", max_lines: int = 75) -> list[tuple[int, int]]:
    """
    Split source code into (start_line, end_line) 1-indexed ranges aligned to
    top-level Python AST function/class boundaries when possible, falling back
    to fixed `max_lines` chunks for non-Python or oversized blocks.
    """
    lines = source_text.splitlines()
    total_lines = max(1, len(lines))
    if file_path and not file_path.endswith(".py"):
        return [(s, min(total_lines, s + max_lines - 1)) for s in range(1, total_lines + 1, max_lines)]

    try:
        tree = ast.parse(source_text)
    except SyntaxError:
        return [(s, min(total_lines, s + max_lines - 1)) for s in range(1, total_lines + 1, max_lines)]

    defs = [
        (node.lineno, getattr(node, "end_lineno", node.lineno) or node.lineno)
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    ]
    if not defs:
        return [(s, min(total_lines, s + max_lines - 1)) for s in range(1, total_lines + 1, max_lines)]

    ranges: list[tuple[int, int]] = []
    cur_start = 1
    for d_start, d_end in defs:
        if d_start > cur_start and (d_end - cur_start + 1) <= max_lines:
            continue
        if d_start > cur_start:
            # Flush preceding lines in max_lines chunks
            for s in range(cur_start, d_start, max_lines):
                ranges.append((s, min(d_start - 1, s + max_lines - 1)))
            cur_start = d_start
        if (d_end - cur_start + 1) > max_lines:
            for s in range(cur_start, d_end + 1, max_lines):
                ranges.append((s, min(d_end, s + max_lines - 1)))
            cur_start = d_end + 1
        else:
            ranges.append((cur_start, d_end))
            cur_start = d_end + 1

    if cur_start <= total_lines:
        for s in range(cur_start, total_lines + 1, max_lines):
            ranges.append((s, min(total_lines, s + max_lines - 1)))

    return ranges or [(1, total_lines)]


def _build_full_course_plan(kb: RepoKnowledgeBase, repo_dir: Path, max_files: int = 80) -> CoursePlan:
    """Build an in-depth, file-by-file CoursePlan covering every core source file."""
    base = _build_deterministic_plan(kb, repo_dir, max_chapters=2)
    chapters: list[ChapterPlan] = [base.chapters[0]]  # Keep Overview / Architecture chapter 1

    journey_ch = _build_feature_journey_chapter(kb, order=2)
    if journey_ch is not None:
        chapters.append(journey_ch)

    # Rank files: entry points first, then files with top symbols, then remaining code files
    ep_set = set(kb.entry_points)
    sym_rank = {s.file_path: i for i, s in enumerate(kb.top_symbols)}
    code_files = [
        f for f in kb.files
        if Path(f.path).suffix.lower() not in _SKIP_EXTS
        and Path(f.path).name.lower() not in _SKIP_FILENAMES
        and not any(
            seg in f.path.lower()
            for seg in ("node_modules/", ".min.", "dist/", "build/", "generated_plugin_registrant", "generatedpluginregistrant")
        )
    ]
    _runner_dirs = ("windows/runner/", "linux/runner/", "macos/runner/", "ios/runner", "android/app/src/")
    code_files.sort(
        key=lambda f: (
            0 if f.path in ep_set else 1,
            1 if any(r in f.path.lower() for r in _runner_dirs) else 0,
            0 if Path(f.path).suffix.lower() in _CODE_EXTS else 1,
            sym_rank.get(f.path, 9999),
            f.path,
        )
    )

    start_order = len(chapters) + 1
    for idx, f_info in enumerate(code_files[:max_files], start=start_order):
        fpath = f_info.path
        full_path = (repo_dir / fpath).resolve()
        if not full_path.is_file():
            continue
        full_text = full_path.read_text(encoding="utf-8", errors="replace")
        total_lines = max(1, len(full_text.splitlines()))
        ch_id = f"ch{idx:02d}_{Path(fpath).stem}"
        scenes: list[SceneSpec] = []
        chunk_size = 75
        chunk_ranges = _ast_chunk_ranges(full_text, file_path=fpath, max_lines=chunk_size)
        for part, (start_l, end_l) in enumerate(chunk_ranges, start=1):
            part_tag = f" (Part {part})" if len(chunk_ranges) > 1 else ""
            scenes.append(
                SceneSpec(
                    scene_id=f"{ch_id}_s{part:02d}",
                    chapter_id=ch_id,
                    title=f"{Path(fpath).name}{part_tag}",
                    learning_objective=f"Walk through {fpath} lines {start_l}-{end_l} in detail.",
                    renderer="remotion_code",
                    scene_kind="code_walkthrough",
                    narration_script=f"Let's inspect {fpath}, lines {start_l} to {end_l}.",
                    evidence=[
                        EvidenceRef(
                            file_path=fpath,
                            start_line=start_l,
                            end_line=end_l,
                            verified_static=True,
                        )
                    ],
                    visual_brief={"style": "remotion_code", "mode": "code_editor", "file_path": fpath},
                )
            )
        chapters.append(
            ChapterPlan(
                chapter_id=ch_id,
                order=idx,
                title=f"Deep Dive: {fpath}",
                summary=f"Line-by-line walkthrough of {fpath} ({total_lines} lines).",
                scenes=scenes,
            )
        )

    chapters.append(_build_contribute_chapter(kb, order=len(chapters) + 1))
    chapters = _inject_prerequisites(chapters, kb, repo_dir=repo_dir)
    return CoursePlan(
        project_name=kb.project_name,
        repo_url=kb.repo_url,
        commit_sha=kb.commit_sha,
        title=f"{kb.project_name} — Full Repository Course",
        overview_summary=f"Full-repository deep-dive course for {kb.project_name}.",
        chapters=chapters,
    )


def estimate_course_cost(plan: CoursePlan, quality: str = "balanced") -> dict[str, Any]:
    """Estimate duration, LLM co-design calls, and CPU Remotion render time before Phase 4/5."""
    scenes = [s for ch in plan.chapters for s in ch.scenes]
    est_duration_sec = sum(max(12.0, s.duration_sec or 15.0) for s in scenes)
    llm_calls = sum(1 for s in scenes if s.scene_kind != "contribute")
    sec_per_scene_min = {"preview": 0.35, "balanced": 0.9, "studio": 2.2}.get(quality, 0.9)
    return {
        "chapters": len(plan.chapters),
        "scenes": len(scenes),
        "estimated_duration_sec": round(est_duration_sec, 1),
        "estimated_llm_calls": llm_calls,
        "estimated_render_minutes": round(len(scenes) * sec_per_scene_min, 1),
        "quality": quality,
    }


def build_course_plan(
    kb: RepoKnowledgeBase,
    repo_dir: Path,
    output_dir: str | Path = "output",
    max_chapters: int = 4,
    use_llm: bool = True,
    full_course: bool = False,
    mode: Optional[str] = None,
) -> CoursePlan:
    """Generate and save `output/<project_name>/course_plan.json`."""
    if mode == "quick":
        max_chapters = max(max_chapters, 6)
    elif mode == "complete":
        max_chapters = max(max_chapters, 14)
    elif mode == "deep":
        full_course = True

    has_key = bool(os.getenv("LLM_API_KEY") or os.getenv("LLM_BASE_URL"))

    if full_course:
        plan = _build_full_course_plan(kb, repo_dir)
    elif use_llm and has_key:
        plan = _run_coro(_plan_chapters_with_llm(kb, repo_dir, max_chapters))
        plan = _run_coro(_enrich_with_llm(plan, kb, repo_dir))
    else:
        plan = _build_deterministic_plan(kb, repo_dir, max_chapters=max_chapters)

    out_path = Path(output_dir) / kb.project_name / "course_plan.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(plan.model_dump_json(indent=2), encoding="utf-8")
    return plan
