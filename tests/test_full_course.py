from pathlib import Path

from src.composer.video_composer import _pick_h264_encoder
from src.curriculum.planner import _build_feature_journey_chapter, build_course_plan
from src.curriculum.v2_storyboarder import _build_arch_sub_events, _build_execution_sub_events
from src.renderers.remotion_bridge import QUALITY_PROFILES
from src.curriculum.v2_schema import (
    AnimationDirectionV2,
    EvidenceRefV2,
    ExecutionStepV2,
    ExecutionTracePayload,
    StateEntryV2,
)
from src.config import FileEntry, RepoKnowledgeBase
from src.qa.v2_qa import audit_direction


def test_scrollable_execution_trace_passes_qa(tmp_path: Path) -> None:
    src_file = tmp_path / "big.py"
    code_lines = [f"x_{i} = {i}" for i in range(1, 61)]
    src_file.write_text("\n".join(code_lines), encoding="utf-8")

    direction = AnimationDirectionV2(
        sceneId="scroll_test",
        primitive="execution_trace",
        title="Scrollable Trace",
        subtitle="big.py",
        provenance="static_inference",
        durationFrames=120,
        evidence=[EvidenceRefV2(file_path="big.py", start_line=1, end_line=60)],
        payload=ExecutionTracePayload(
            filePath="big.py",
            language="python",
            code="\n".join(code_lines),
            steps=[
                ExecutionStepV2(
                    startFrame=0,
                    endFrame=59,
                    highlightLines=[1, 2, 3],
                    caption="Top of file",
                    focusTarget="code",
                    inputEntries=[StateEntryV2(key="a", value="1")],
                    outputEntries=[StateEntryV2(key="b", value="2")],
                ),
                ExecutionStepV2(
                    startFrame=60,
                    endFrame=119,
                    highlightLines=[50, 51, 52],
                    caption="Scrolled to bottom of file",
                    focusTarget="code",
                    inputEntries=[StateEntryV2(key="x_50", value="50")],
                    outputEntries=[StateEntryV2(key="x_52", value="52")],
                ),
            ],
        ),
    )
    qa = audit_direction(direction, repo_dir=tmp_path)
    assert qa.passed, f"QA failed: {qa.structural_errors} {qa.geometric_errors} {qa.temporal_errors}"


def test_full_course_planner_covers_all_code_files(tmp_path: Path) -> None:
    files = []
    for name in ["app.py", "worker.py", "utils.py", "models.py", "routes.py"]:
        (tmp_path / name).write_text("\n".join([f"line_{i} = {i}" for i in range(90)]), encoding="utf-8")
        files.append(FileEntry(path=name, language="python", line_count=90, size_bytes=900))

    kb = RepoKnowledgeBase(
        project_name="DemoFull",
        repo_url="https://github.com/user/DemoFull",
        commit_sha="deadbeef",
        entry_points=["app.py"],
        files=files,
    )
    plan = build_course_plan(kb, tmp_path, output_dir=tmp_path / "out", use_llm=False, full_course=True)
    # 1 overview + 5 code files (each 90 lines -> 2 chunked scenes) + 1 contribute = 7 chapters
    assert len(plan.chapters) == 7
    assert len(plan.chapters[1].scenes) == 2


def test_h264_encoder_prefers_fast_h264() -> None:
    enc = _pick_h264_encoder()
    assert enc[0] == "-c:v"
    assert enc[1] in ("h264_nvenc", "libx264", "libopenh264", "libsvtav1", "mpeg4")


def test_timeline_sub_events_and_feature_journey() -> None:
    exec_subs = _build_execution_sub_events(0, 179, [1, 2, 3, 4])
    assert len(exec_subs) >= 2
    assert exec_subs[0].startFrame == 0 and exec_subs[-1].endFrame == 179

    arch_subs = _build_arch_sub_events(0, 149, ["n0", "n1"], ["e0", "e1"])
    assert len(arch_subs) == 2

    kb = RepoKnowledgeBase(
        project_name="JourneyDemo",
        repo_url="https://github.com/user/JourneyDemo",
        commit_sha="deadbeef",
        entry_points=["app.py"],
        graph_edges=[("app.py", "worker.py", "calls"), ("worker.py", "db.py", "writes")],
        files=[FileEntry(path="app.py", language="python", line_count=50, size_bytes=500)],
    )
    ch = _build_feature_journey_chapter(kb)
    assert ch is not None
    assert ch.scenes[0].scene_kind == "data_flow"
    assert set(QUALITY_PROFILES.keys()) == {"preview", "balanced", "studio"}
