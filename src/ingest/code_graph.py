"""
RepoTutor Ingestion — Deterministic Code Graph
----------------------------------------------
Wraps salvaged `codegraph` (Tree-sitter + NetworkX MultiDiGraph + PageRank)
to extract ranked symbols, file dependencies, and call/import edges.
"""

from __future__ import annotations

from pathlib import Path

import networkx as nx
from codegraph import CodeGraph
from codegraph.ranker import _to_simple_digraph

from src.config import SymbolInfo


def analyze_code_graph(
    repo_path: Path,
    top_k_symbols: int = 40,
) -> tuple[list[SymbolInfo], list[tuple[str, str, str]]]:
    """
    Build Tree-sitter + NetworkX graph for `repo_path` and return:
    - top_symbols: PageRank-ranked SymbolInfo records
    - graph_edges: (source, target, relation_kind) tuples
    """
    cg = CodeGraph(str(repo_path), cache=False)
    graph: nx.MultiDiGraph = cg._graph

    # Compute PageRank over the weighted dependency/call graph
    file_scores: dict[str, float] = {}
    if graph is not None and graph.number_of_nodes() > 0:
        simple = _to_simple_digraph(graph)
        try:
            file_scores = nx.pagerank(simple, weight="weight")
        except (nx.PowerIterationFailedConvergence, ImportError):
            from networkx.algorithms.link_analysis.pagerank_alg import _pagerank_python
            try:
                file_scores = _pagerank_python(simple, weight="weight")
            except Exception:
                file_scores = {n: 1.0 / max(1, simple.number_of_nodes()) for n in simple.nodes()}

    # Collect edges
    edges: list[tuple[str, str, str]] = []
    calls_by_file: dict[str, list[str]] = {}
    called_by_file: dict[str, list[str]] = {}

    if graph is not None:
        for u, v, data in graph.edges(data=True):
            kind = str(data.get("kind", "imports"))
            edges.append((str(u), str(v), kind))
            calls_by_file.setdefault(str(u), []).append(str(v))
            called_by_file.setdefault(str(v), []).append(str(u))

    # Extract symbols weighted by file PageRank + symbol kind
    kind_boost = {
        "class": 1.3,
        "function": 1.15,
        "method": 1.0,
        "interface": 1.2,
    }
    symbols: list[SymbolInfo] = []
    for rel_path, finfo in cg._files.items():
        base_score = float(file_scores.get(rel_path, 0.0))
        for sym in finfo.symbols:
            kind_str = sym.kind.value if hasattr(sym.kind, "value") else str(sym.kind)
            if kind_str not in ("class", "function", "method", "interface"):
                continue
            score = base_score * kind_boost.get(kind_str, 1.0)
            symbols.append(
                SymbolInfo(
                    name=sym.name,
                    kind=kind_str,
                    file_path=rel_path,
                    start_line=max(1, int(sym.line)),
                    end_line=max(int(sym.line), int(sym.end_line or sym.line)),
                    pagerank_score=round(score, 6),
                    calls=sorted(set(calls_by_file.get(rel_path, [])))[:10],
                    called_by=sorted(set(called_by_file.get(rel_path, [])))[:10],
                )
            )

    symbols.sort(key=lambda s: (-s.pagerank_score, s.file_path, s.start_line))
    return symbols[:top_k_symbols], edges
