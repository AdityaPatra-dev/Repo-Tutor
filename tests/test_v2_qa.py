from pathlib import Path
import subprocess

from src.composer.video_composer import mux_and_verify_v2
from src.curriculum.v2_schema import (
    AnimationDirectionV2,
    ArchFlowPayload,
    ArchNodeV2,
    ArchStepV2,
    ExecutionStepV2,
    ExecutionTracePayload,
    MagicCodePayload,
    MagicCodeStepV2,
    MemoryStatePayload,
    MemoryStepV2,
    SequenceActorV2,
    SequenceFlowPayload,
    SequenceMessageV2,
    StackFrameVarV2,
)
from src.qa.v2_qa import audit_direction, verify_keyframes_not_blank, verify_rendered_mp4


def test_audit_direction_passes_clean_arch():
    direction = AnimationDirectionV2(
        sceneId="qa_arch",
        primitive="arch_flow",
        title="Clean Arch",
        durationFrames=120,
        payload=ArchFlowPayload(
            nodes=[ArchNodeV2(id="a", label="main.py"), ArchNodeV2(id="b", label="flow.py")],
            edges=[],
            steps=[
                ArchStepV2(startFrame=0, endFrame=59, caption="Step one.", activeNodes=["a"]),
                ArchStepV2(startFrame=60, endFrame=119, caption="Step two.", activeNodes=["b"]),
            ],
        ),
    )
    report = audit_direction(direction)
    assert report.passed is True
    assert report.structural_errors == []
    assert report.geometric_errors == []
    assert report.temporal_errors == []


def test_audit_direction_catches_geometric_and_temporal_defects():
    direction = AnimationDirectionV2(
        sceneId="qa_bad",
        primitive="execution_trace",
        title="Too Long & Too Fast",
        durationFrames=60,
        payload=ExecutionTracePayload(
            filePath="app.py",
            code="x = '" + ("a" * 90) + "'",
            steps=[
                ExecutionStepV2(
                    startFrame=0,
                    endFrame=10,  # too short (< 30 frames)
                    highlightLines=[1],
                    caption="Short hold.",
                ),
                ExecutionStepV2(
                    startFrame=25,  # temporal gap 10 -> 25
                    endFrame=59,
                    highlightLines=[1],
                    caption="After gap.",
                ),
            ],
        ),
    )
    report = audit_direction(direction)
    assert report.passed is False
    assert any("exceeds 76 chars" in e for e in report.geometric_errors)
    assert any("hold too short" in e for e in report.temporal_errors)
    assert any("Temporal gap" in e for e in report.temporal_errors)


def test_mux_and_verify_v2_with_loudnorm(tmp_path: Path):
    vid = tmp_path / "clip.mp4"
    aud = tmp_path / "narration.wav"
    out = tmp_path / "muxed.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#0B0F17:s=1920x1080:d=1:r=30",
            "-c:v", "libsvtav1", "-preset", "8", str(vid),
        ],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
            str(aud),
        ],
        check=True,
        capture_output=True,
    )
    errs = mux_and_verify_v2(vid, aud, out)
    assert errs == []
    assert verify_rendered_mp4(out, require_audio=True) == []


def test_audit_direction_catches_sequence_memory_and_magic_content_errors():
    seq_bad = AnimationDirectionV2(
        sceneId="seq_bad",
        primitive="sequence_flow",
        title="Bad Seq",
        durationFrames=90,
        payload=SequenceFlowPayload(
            actors=[SequenceActorV2(id="a0", label="A"), SequenceActorV2(id="a1", label="B")],
            messages=[SequenceMessageV2(id="m0", **{"from": "a0"}, to="missing", label="call", startFrame=0, caption="hi")],
        ),
    )
    assert any("unknown actor" in e for e in audit_direction(seq_bad).structural_errors)

    mem_bad = AnimationDirectionV2(
        sceneId="mem_bad",
        primitive="memory_state",
        title="Bad Mem",
        durationFrames=90,
        payload=MemoryStatePayload(
            steps=[
                MemoryStepV2(
                    startFrame=0,
                    endFrame=89,
                    caption="Dangling ref",
                    stackVars=[StackFrameVarV2(name="x", refId="nope")],
                    heapObjects=[],
                )
            ]
        ),
    )
    assert any("not in heapObjects" in e for e in audit_direction(mem_bad).structural_errors)

    mag_bad = AnimationDirectionV2(
        sceneId="mag_bad",
        primitive="magic_code",
        title="Bad Magic",
        durationFrames=90,
        payload=MagicCodePayload(
            filePath="a.py",
            steps=[MagicCodeStepV2(startFrame=0, endFrame=89, code="x = 1", highlightLines=[99], caption="OOB")],
        ),
    )
    assert any("out of bounds" in e for e in audit_direction(mag_bad).structural_errors)


def test_verify_keyframes_not_blank(tmp_path: Path):
    blank_mp4 = tmp_path / "blank.mp4"
    good_mp4 = tmp_path / "good.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=black:s=320x180:d=1:r=30", "-c:v", "libsvtav1", "-preset", "8", str(blank_mp4)],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=s=320x180:d=1:r=30", "-c:v", "libsvtav1", "-preset", "8", str(good_mp4)],
        check=True,
        capture_output=True,
    )
    assert len(verify_keyframes_not_blank(blank_mp4, sample_count=2)) >= 1
    assert verify_keyframes_not_blank(good_mp4, sample_count=2) == []
