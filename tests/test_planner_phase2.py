from pathlib import Path

from src.config import FileEntry, RepoKnowledgeBase, SymbolInfo
from src.curriculum.planner import (
    _ast_chunk_ranges,
    build_course_plan,
    estimate_course_cost,
)


def test_default_plan_includes_feature_journey_and_per_file_flow(tmp_path: Path) -> None:
    (tmp_path / "core.py").write_text("\n".join(f"x_{i} = {i}" for i in range(40)), encoding="utf-8")
    (tmp_path / "helper.py").write_text("def lone():\n    return 1\n", encoding="utf-8")

    kb = RepoKnowledgeBase(
        project_name="Phase2Demo",
        repo_url="",
        commit_sha="abc",
        entry_points=["core.py"],
        graph_edges=[("core.py", "helper.py", "calls"), ("core.py", "db.py", "writes")],
        top_symbols=[
            SymbolInfo(name="run_a", kind="function", file_path="core.py", start_line=1, end_line=15, pagerank=0.9),
            SymbolInfo(name="run_b", kind="function", file_path="core.py", start_line=16, end_line=35, pagerank=0.8),
            SymbolInfo(name="lone", kind="function", file_path="helper.py", start_line=1, end_line=2, pagerank=0.2),
        ],
        files=[
            FileEntry(path="core.py", language="python", line_count=40, size_bytes=400),
            FileEntry(path="helper.py", language="python", line_count=2, size_bytes=20),
        ],
    )
    plan = build_course_plan(kb, tmp_path, output_dir=tmp_path / "out", max_chapters=4, use_llm=False)
    ch_ids = [ch.chapter_id for ch in plan.chapters]
    assert "ch02_feature_journey" in ch_ids

    core_ch = next(ch for ch in plan.chapters if "core" in ch.chapter_id)
    assert core_ch.scenes[0].scene_kind == "architecture"
    assert core_ch.scenes[0].visual_brief.get("diagram_type") == "file_flow"

    helper_ch = next(ch for ch in plan.chapters if "helper" in ch.chapter_id)
    assert all(s.scene_kind == "code_walkthrough" for s in helper_ch.scenes)


def test_ast_chunk_ranges_preserves_function_boundaries() -> None:
    lines = [f"pad_{i} = {i}" for i in range(1, 60)]
    lines.append("def intact_func():")
    lines.extend([f"    v_{j} = {j}" for j in range(28)])
    lines.append("    return 1")
    src = "\n".join(lines)
    ranges = _ast_chunk_ranges(src, file_path="mod.py", max_lines=75)
    # The function starts at line 60 and ends at line 89; it must stay in one chunk
    assert any(start <= 60 and end >= 89 for start, end in ranges), f"Function split across chunks: {ranges}"


def test_estimate_course_cost_and_modes(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text("def main():\n    return 0\n", encoding="utf-8")
    kb = RepoKnowledgeBase(
        project_name="CostDemo",
        repo_url="",
        commit_sha="abc",
        entry_points=["app.py"],
        top_symbols=[SymbolInfo(name="main", kind="function", file_path="app.py", start_line=1, end_line=2, pagerank=1.0)],
        files=[FileEntry(path="app.py", language="python", line_count=2, size_bytes=25)],
    )
    plan = build_course_plan(kb, tmp_path, output_dir=tmp_path / "out", use_llm=False, mode="quick")
    cost = estimate_course_cost(plan, quality="balanced")
    assert cost["chapters"] == len(plan.chapters)
    assert cost["scenes"] >= 3
    assert cost["estimated_render_minutes"] > 0
