"""
Repo-Tutor V2 Shared Animation Direction Schema
-----------------------------------------------
Single source of truth for V2 scene payloads, evidence validation,
and parallel timeline/layer conflict checks.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal, Optional, Union

from pydantic import BaseModel, Field, model_validator

ProvenanceTag = Literal["observed", "test_derived", "static_inference", "illustrative"]
PrimitiveKind = Literal[
    "repo_intro",
    "arch_flow",
    "magic_code",
    "execution_trace",
    "sequence_flow",
    "memory_state",
    "terminal_demo",
    "diff_evolution",
]
AssetKind = Literal[
    "server",
    "database",
    "queue",
    "file",
    "terminal",
    "folder",
    "git",
    "api",
    "cpu",
    "transform",
    "module",
]


class EvidenceRefV2(BaseModel):
    file_path: str
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    symbol: Optional[str] = None

    @model_validator(mode="after")
    def _check_range(self) -> "EvidenceRefV2":
        if self.end_line < self.start_line:
            raise ValueError("end_line must be >= start_line")
        return self


class RepoTreeItemV2(BaseModel):
    path: str
    role: str
    kind: AssetKind = "file"
    langTag: Optional[str] = None
    iconUri: Optional[str] = None
    depth: int = Field(default=0, ge=0, le=3)
    highlight: bool = False
    children: list["RepoTreeItemV2"] = Field(default_factory=list)


class TechBadgeV2(BaseModel):
    name: str
    iconUri: Optional[str] = None
    triggerFrame: int = 0


class LanguageShareV2(BaseModel):
    name: str
    percent: float
    color: str


class RepoIntroStepV2(BaseModel):
    startFrame: int = Field(ge=0)
    endFrame: int = Field(gt=0)
    activeIndex: int = Field(ge=-1)
    caption: str


class RepoIntroPayload(BaseModel):
    repoName: str
    tagline: str
    repoUrl: Optional[str] = None
    previewImageUrl: Optional[str] = None
    techStack: list[str] = Field(default_factory=list)
    techStackIcons: list[TechBadgeV2] = Field(default_factory=list)
    languageBreakdown: list[LanguageShareV2] = Field(default_factory=list)
    langBarTriggerFrame: Optional[int] = None
    cliCommand: str
    caption: str
    treeItems: list[RepoTreeItemV2] = Field(min_length=1, max_length=16)
    steps: list[RepoIntroStepV2] = Field(default_factory=list)


class ArchNodeV2(BaseModel):
    id: str
    label: str
    subtitle: Optional[str] = None
    kind: AssetKind = "module"
    accent: Optional[str] = None


class ArchEdgeV2(BaseModel):
    id: str
    source: str
    target: str
    label: Optional[str] = None


class TimelineSubEventV2(BaseModel):
    startFrame: int = Field(ge=0)
    endFrame: int = Field(gt=0)
    highlightLines: list[int] = Field(default_factory=list)
    activeNodes: list[str] = Field(default_factory=list)
    activeEdges: list[str] = Field(default_factory=list)
    pulseKey: Optional[str] = None


class ArchStepV2(BaseModel):
    startFrame: int = Field(ge=0)
    endFrame: int = Field(gt=0)
    caption: str
    activeNodes: list[str] = Field(default_factory=list)
    activeEdges: list[str] = Field(default_factory=list)
    cameraFocus: Optional[str] = "overview"
    subEvents: list[TimelineSubEventV2] = Field(default_factory=list)


class ArchFlowPayload(BaseModel):
    nodes: list[ArchNodeV2] = Field(min_length=1)
    edges: list[ArchEdgeV2] = Field(default_factory=list)
    steps: list[ArchStepV2] = Field(min_length=1)


class CodeCalloutV2(BaseModel):
    line: int = Field(ge=1)
    label: str
    accent: Optional[str] = None


class MagicCodeStepV2(BaseModel):
    startFrame: int = Field(ge=0)
    endFrame: int = Field(gt=0)
    code: str
    highlightLines: list[int] = Field(default_factory=list)
    caption: str
    callout: Optional[CodeCalloutV2] = None


class MagicCodePayload(BaseModel):
    filePath: str
    language: str = "python"
    steps: list[MagicCodeStepV2] = Field(min_length=1)


class StateEntryV2(BaseModel):
    key: str
    value: str
    status: Literal["unchanged", "read", "added", "updated"] = "unchanged"


class ExecutionStepV2(BaseModel):
    startFrame: int = Field(ge=0)
    endFrame: int = Field(gt=0)
    highlightLines: list[int] = Field(default_factory=list)
    caption: str
    focusTarget: Literal["overview", "code", "state"] = "overview"
    edgeLabel: Optional[str] = None
    inputLabel: Optional[str] = None
    outputLabel: Optional[str] = None
    inputEntries: list[StateEntryV2] = Field(default_factory=list)
    outputEntries: list[StateEntryV2] = Field(default_factory=list)
    subEvents: list[TimelineSubEventV2] = Field(default_factory=list)


class ExecutionTracePayload(BaseModel):
    filePath: str
    language: str = "python"
    code: str
    steps: list[ExecutionStepV2] = Field(min_length=1)


class SequenceActorV2(BaseModel):
    id: str
    label: str
    subtitle: Optional[str] = None
    kind: AssetKind = "module"
    accent: Optional[str] = None


class SequenceMessageV2(BaseModel):
    id: str
    from_actor: str = Field(alias="from")
    to: str
    label: str
    kind: Literal["request", "response", "async"] = "request"
    startFrame: int = Field(ge=0)
    durationFrames: int = Field(default=24, gt=0)
    caption: str

    model_config = {"populate_by_name": True}


class SequenceFlowPayload(BaseModel):
    actors: list[SequenceActorV2] = Field(min_length=2)
    messages: list[SequenceMessageV2] = Field(min_length=1)


class StackFrameVarV2(BaseModel):
    name: str
    refId: Optional[str] = None
    inlineValue: Optional[str] = None
    accent: Optional[str] = None


class HeapEntryV2(BaseModel):
    key: str
    value: str
    changed: bool = False


class HeapObjectV2(BaseModel):
    id: str
    typeLabel: str
    entries: list[HeapEntryV2] = Field(default_factory=list)


class MemoryStepV2(BaseModel):
    startFrame: int = Field(ge=0)
    endFrame: int = Field(gt=0)
    caption: str
    stackVars: list[StackFrameVarV2] = Field(default_factory=list)
    heapObjects: list[HeapObjectV2] = Field(default_factory=list)


class MemoryStatePayload(BaseModel):
    steps: list[MemoryStepV2] = Field(min_length=1)


class TerminalDemoStepV2(BaseModel):
    startFrame: int = Field(ge=0)
    endFrame: int = Field(gt=0)
    command: str
    outputLines: list[str] = Field(default_factory=list)
    caption: str
    status: Literal["ok", "running", "error"] = "ok"


class TerminalDemoPayload(BaseModel):
    shellLabel: Optional[str] = "$"
    steps: list[TerminalDemoStepV2] = Field(min_length=1)


class DiffEvolutionStepV2(BaseModel):
    startFrame: int = Field(ge=0)
    endFrame: int = Field(gt=0)
    focusSide: Literal["before", "after", "split"] = "split"
    highlightBeforeLines: list[int] = Field(default_factory=list)
    highlightAfterLines: list[int] = Field(default_factory=list)
    caption: str


class DiffEvolutionPayload(BaseModel):
    filePath: str
    beforeCode: str
    afterCode: str
    steps: list[DiffEvolutionStepV2] = Field(min_length=1)


class TimelineEventV2(BaseModel):
    id: str
    layer: Literal["camera", "code", "state", "data_flow", "caption"]
    target: str
    startFrame: int = Field(ge=0)
    durationFrames: int = Field(gt=0)
    dependsOn: list[str] = Field(default_factory=list)


class AnimationDirectionV2(BaseModel):
    schemaVersion: Literal["2.0"] = "2.0"
    sceneId: str
    primitive: PrimitiveKind
    title: str
    subtitle: Optional[str] = None
    provenance: ProvenanceTag = "static_inference"
    fps: Literal[30] = 30
    durationFrames: int = Field(ge=30)
    evidence: list[EvidenceRefV2] = Field(default_factory=list)
    timelineEvents: list[TimelineEventV2] = Field(default_factory=list)
    payload: Union[
        RepoIntroPayload,
        ArchFlowPayload,
        MagicCodePayload,
        ExecutionTracePayload,
        SequenceFlowPayload,
        MemoryStatePayload,
        TerminalDemoPayload,
        DiffEvolutionPayload,
    ]


def validate_direction(direction: AnimationDirectionV2, repo_dir: Optional[Path] = None) -> list[str]:
    """Validate evidence files/lines, timeline dependencies, and layer/target conflicts."""
    errors: list[str] = []

    if repo_dir is not None:
        for ev in direction.evidence:
            target = (repo_dir / ev.file_path).resolve()
            if not target.is_file():
                errors.append(f"Missing evidence file: {ev.file_path}")
                continue
            line_count = len(target.read_text(encoding="utf-8", errors="replace").splitlines())
            if ev.end_line > line_count:
                errors.append(
                    f"Evidence line out of range for {ev.file_path}: {ev.end_line} > {line_count}"
                )

    # Check step bounds & same-layer+target conflicts
    seen_ids = {ev.id for ev in direction.timelineEvents}
    for ev in direction.timelineEvents:
        for dep in ev.dependsOn:
            if dep not in seen_ids:
                errors.append(f"TimelineEvent {ev.id} depends on unknown event {dep}")

    by_slot: dict[tuple[str, str], list[TimelineEventV2]] = {}
    for ev in direction.timelineEvents:
        by_slot.setdefault((ev.layer, ev.target), []).append(ev)
    for (layer, target), group in by_slot.items():
        group.sort(key=lambda item: item.startFrame)
        for a, b in zip(group, group[1:]):
            if b.startFrame < a.startFrame + a.durationFrames:
                errors.append(
                    f"Conflicting timeline events on ({layer}, {target}): {a.id} overlaps {b.id}"
                )

    return errors


def export_json_schema(output_path: Path) -> Path:
    """Export canonical JSON Schema for contract parity with TypeScript."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    schema = AnimationDirectionV2.model_json_schema(by_alias=True)
    output_path.write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8")
    return output_path
