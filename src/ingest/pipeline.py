"""
RepoTutor Ingestion Pipeline
----------------------------
Combines `fetch_repository` + `analyze_code_graph` into a commit-pinned
RepoKnowledgeBase saved at `output/<project_name>/knowledge_base.json`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from src.config import RepoKnowledgeBase
from src.ingest.code_graph import analyze_code_graph
from src.ingest.repo_fetcher import fetch_repository


def build_knowledge_base(
    repo_url_or_path: str,
    output_dir: str | Path = "output",
    project_name: Optional[str] = None,
) -> RepoKnowledgeBase:
    """Ingest a GitHub URL or local path and persist `knowledge_base.json`."""
    out_root = Path(output_dir)
    fetched = fetch_repository(repo_url_or_path, out_root, project_name=project_name)
    top_symbols, graph_edges = analyze_code_graph(fetched.local_path)

    kb = RepoKnowledgeBase(
        repo_url=fetched.repo_url,
        commit_sha=fetched.commit_sha,
        project_name=fetched.project_name,
        tech_stack=fetched.tech_stack,
        entry_points=fetched.entry_points,
        files=fetched.files,
        top_symbols=top_symbols,
        graph_edges=graph_edges,
        setup_commands=fetched.setup_commands,
        test_commands=fetched.test_commands,
    )

    project_out = out_root / fetched.project_name
    project_out.mkdir(parents=True, exist_ok=True)
    kb_path = project_out / "knowledge_base.json"
    kb_path.write_text(kb.model_dump_json(indent=2), encoding="utf-8")
    return kb


if __name__ == "__main__":
    import sys

    target = sys.argv[1] if len(sys.argv) > 1 else "third_party/pocketflow-tutorial"
    result = build_knowledge_base(target)
    print(
        f"KnowledgeBase built for {result.project_name} @ {result.commit_sha[:8]}: "
        f"{len(result.files)} files, {len(result.top_symbols)} ranked symbols, "
        f"{len(result.graph_edges)} edges"
    )
