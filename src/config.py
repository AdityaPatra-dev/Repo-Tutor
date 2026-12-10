"""
RepoTutor Core Data Contracts
-----------------------------
Unified Pydantic schemas connecting:
- RepoKnowledgeBase (Phase 2: FetchRepo + codegraph Tree-sitter/NetworkX)
- CoursePlan / ChapterPlan / SceneSpec (Phase 3: PocketFlow + repo-tutor + Validator)
- Audio timing & Dual Renderers (Phase 4 & 5: Edge TTS + Code2Video Manim + Remotion)
"""

from typing import Literal, Optional
from pydantic import BaseModel, Field


class EvidenceRef(BaseModel):
    """Commit-pinned source reference backing an explanation or scene."""
    file_path: str
    start_line: int = Field(..., ge=1)
    end_line: int = Field(..., ge=1)
    symbol_name: Optional[str] = None
    verified_static: bool = False


class SymbolInfo(BaseModel):
    """Extracted symbol from Tree-sitter + NetworkX PageRank."""
    name: str
    kind: str  # function, class, method, module
    file_path: str
    start_line: int
    end_line: int
    pagerank_score: float = 0.0
    calls: list[str] = Field(default_factory=list)
    called_by: list[str] = Field(default_factory=list)


class FileEntry(BaseModel):
    """Tracked source file in the repository."""
    path: str
    language: str
    line_count: int
    summary: Optional[str] = None


class RepoKnowledgeBase(BaseModel):
    """Deterministic + structured repository knowledge base pinned to a commit."""
    repo_url: str
    commit_sha: str
    project_name: str
    tech_stack: list[str] = Field(default_factory=list)
    entry_points: list[str] = Field(default_factory=list)
    files: list[FileEntry] = Field(default_factory=list)
    top_symbols: list[SymbolInfo] = Field(default_factory=list)
    graph_edges: list[tuple[str, str, str]] = Field(
        default_factory=list,
        description="(source_id, target_id, relation_type)",
    )
    setup_commands: list[str] = Field(default_factory=list)
    test_commands: list[str] = Field(default_factory=list)


class SceneBeat(BaseModel):
    """Sentence-level audio & visual beat inside a SceneSpec."""
    beat_id: str
    order: int
    text: str
    start_sec: float
    end_sec: float
    duration_sec: float


class SceneSpec(BaseModel):
    """Single narrated visual scene (Manim conceptual or Remotion code walkthrough)."""
    scene_id: str
    chapter_id: str
    title: str
    learning_objective: str
    renderer: Literal["manim", "remotion_code"]
    scene_kind: Literal[
        "overview",
        "prerequisite_primer",
        "architecture",
        "code_walkthrough",
        "data_flow",
        "contribute",
    ] = "code_walkthrough"
    narration_script: str
    duration_sec: Optional[float] = None
    audio_path: Optional[str] = None
    subtitle_path: Optional[str] = None
    video_path: Optional[str] = None
    beats: list[SceneBeat] = Field(default_factory=list)
    evidence: list[EvidenceRef] = Field(default_factory=list)
    visual_brief: dict = Field(default_factory=dict)


class ChapterPlan(BaseModel):
    """Ordered chapter in the generated course."""
    chapter_id: str
    order: int
    title: str
    summary: str
    prerequisites: list[str] = Field(default_factory=list)
    scenes: list[SceneSpec] = Field(default_factory=list)


class CoursePlan(BaseModel):
    """Complete RepoTutor course specification."""
    repo_url: str
    commit_sha: str
    project_name: str
    title: str
    target_learner: str = "Developer familiar with programming basics, new to this stack"
    chapters: list[ChapterPlan] = Field(default_factory=list)
