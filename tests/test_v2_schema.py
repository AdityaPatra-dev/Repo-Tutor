from pathlib import Path
import json

from src.config import EvidenceRef, SceneBeat, SceneSpec
from src.curriculum.v2_schema import (
    AnimationDirectionV2,
    EvidenceRefV2,
    RepoIntroPayload,
    RepoTreeItemV2,
    TimelineEventV2,
    validate_direction,
)
from src.curriculum.v2_storyboarder import (
    build_deterministic_direction,
    parse_and_validate_direction,
)


def test_deterministic_arch_direction_valid(tmp_path: Path):
    repo_dir = tmp_path
    (repo_dir / "flow.py").write_text("\n".join(f"line_{i} = {i}" for i in range(1, 25)), encoding="utf-8")
    scene = SceneSpec(
        scene_id="ch01_s01",
        chapter_id="ch01",
        title="PocketFlow Architecture",
        learning_objective="Understand the pipeline stages",
        renderer="remotion_code",
        scene_kind="architecture",
        duration_sec=12.0,
        narration_script="Overview of the pipeline.",
        evidence=[EvidenceRef(file_path="flow.py", start_line=1, end_line=20)],
        visual_brief={
            "nodes": ["main.py", "FetchRepo", "WriteChapters"],
            "edges": [["main.py", "FetchRepo", "shared"], ["FetchRepo", "WriteChapters", "chapters"]],
        },
        beats=[
            SceneBeat(beat_id="b1", order=1, text="main.py starts the flow.", start_sec=0.0, end_sec=6.0, duration_sec=6.0),
            SceneBeat(beat_id="b2", order=2, text="FetchRepo feeds WriteChapters.", start_sec=6.0, end_sec=12.0, duration_sec=6.0),
        ],
    )
    direction = build_deterministic_direction(scene, repo_dir)
    assert direction.primitive == "arch_flow"
    assert direction.durationFrames == 360
    assert validate_direction(direction, repo_dir=repo_dir) == []


def test_evidence_bounds_rejected(tmp_path: Path):
    sample = tmp_path / "app.py"
    sample.write_text("x = 1\ny = 2\n", encoding="utf-8")
    direction = AnimationDirectionV2(
        sceneId="s1",
        primitive="repo_intro",
        title="Intro",
        durationFrames=90,
        evidence=[EvidenceRefV2(file_path="app.py", start_line=1, end_line=99)],
        payload=RepoIntroPayload(
            repoName="app",
            tagline="demo",
            cliCommand="python app.py",
            caption="demo",
            treeItems=[RepoTreeItemV2(path="app.py", role="entry")],
        ),
    )
    errs = validate_direction(direction, repo_dir=tmp_path)
    assert any("out of range" in e for e in errs)


def test_parallel_layers_allowed_same_slot_rejected():
    base = dict(
        sceneId="s2",
        primitive="repo_intro",
        title="Layers",
        durationFrames=120,
        payload=RepoIntroPayload(
            repoName="app",
            tagline="demo",
            cliCommand="python app.py",
            caption="demo",
            treeItems=[RepoTreeItemV2(path="app.py", role="entry")],
        ),
    )
    # Parallel non-conflicting layers should pass
    ok = AnimationDirectionV2(
        **base,
        timelineEvents=[
            TimelineEventV2(id="e1", layer="code", target="editor", startFrame=0, durationFrames=60),
            TimelineEventV2(id="e2", layer="data_flow", target="packet1", startFrame=15, durationFrames=45, dependsOn=["e1"]),
        ],
    )
    assert validate_direction(ok) == []

    # Same (layer, target) overlapping should fail
    conflict = AnimationDirectionV2(
        **base,
        timelineEvents=[
            TimelineEventV2(id="e1", layer="camera", target="stage", startFrame=0, durationFrames=60),
            TimelineEventV2(id="e2", layer="camera", target="stage", startFrame=30, durationFrames=60),
        ],
    )
    errs = validate_direction(conflict)
    assert any("Conflicting timeline events" in e for e in errs)


def test_parse_and_validate_json():
    raw = json.dumps({
        "schemaVersion": "2.0",
        "sceneId": "s3",
        "primitive": "repo_intro",
        "title": "Demo",
        "provenance": "static_inference",
        "fps": 30,
        "durationFrames": 90,
        "payload": {
            "repoName": "demo",
            "tagline": "fast",
            "cliCommand": "python main.py",
            "caption": "starts here",
            "treeItems": [{"path": "main.py", "role": "entry"}],
        },
    })
    direction, errs = parse_and_validate_direction(raw)
    assert errs == []
    assert direction is not None
    assert direction.primitive == "repo_intro"
