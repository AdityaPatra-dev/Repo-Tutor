import json
from pathlib import Path

from src.audio.word_sync import SceneTimingTrack, WordTiming
from src.config import EvidenceRef, SceneBeat, SceneSpec
from src.curriculum.v2_builders import build_word_anchored_sub_events, select_primitive_for_scene
from src.curriculum.v2_schema import validate_direction
from src.curriculum.v2_storyboarder import build_deterministic_direction


def _make_scene(
    scene_id: str,
    title: str,
    file_path: str,
    end_line: int,
    scene_kind: str = "code_walkthrough",
    objective: str = "Understand implementation",
    visual_brief: dict | None = None,
) -> SceneSpec:
    return SceneSpec(
        scene_id=scene_id,
        chapter_id="ch02",
        title=title,
        learning_objective=objective,
        renderer="remotion_code",
        scene_kind=scene_kind,
        duration_sec=10.0,
        narration_script="First we initialize the state. Then we process items in a loop. Finally we return the result.",
        evidence=[EvidenceRef(file_path=file_path, start_line=1, end_line=end_line)],
        visual_brief=visual_brief or {},
        beats=[
            SceneBeat(beat_id="b1", order=1, text="Initialize state.", start_sec=0.0, end_sec=3.3, duration_sec=3.3),
            SceneBeat(beat_id="b2", order=2, text="Process items.", start_sec=3.3, end_sec=6.6, duration_sec=3.3),
            SceneBeat(beat_id="b3", order=3, text="Return result.", start_sec=6.6, end_sec=10.0, duration_sec=3.4),
        ],
    )


def test_deterministic_builders_for_all_unused_primitives(tmp_path: Path) -> None:
    # 1. sequence_flow from async/multi-target calls
    seq_file = tmp_path / "handler.py"
    seq_code = (
        "async def handle_request(req):\n"
        "    user = await auth_client.verify(req)\n"
        "    order = await db_repo.fetch_order(user)\n"
        "    await queue_bus.publish(order)\n"
        "    return order\n"
    )
    seq_file.write_text(seq_code, encoding="utf-8")
    seq_scene = _make_scene("s_seq", "Async Request Flow", "handler.py", 5, objective="Trace async request flow")
    prim, conf, _ = select_primitive_for_scene(seq_scene, seq_code)
    assert prim == "sequence_flow" and conf == "high"
    seq_dir = build_deterministic_direction(seq_scene, tmp_path)
    assert seq_dir.primitive == "sequence_flow"
    assert validate_direction(seq_dir, repo_dir=tmp_path) == []
    dumped = json.loads(seq_dir.model_dump_json(by_alias=True))
    assert "from" in dumped["payload"]["messages"][0]

    # 2. memory_state from loop + mutations
    mem_file = tmp_path / "cache.py"
    mem_code = (
        "def build_cache(items):\n"
        "    cache = {}\n"
        "    order = []\n"
        "    for item in items:\n"
        "        cache[item] = True\n"
        "        order.append(item)\n"
        "    return cache, order\n"
    )
    mem_file.write_text(mem_code, encoding="utf-8")
    mem_scene = _make_scene("s_mem", "Cache State Mutation", "cache.py", 7, objective="Track cache state")
    prim, conf, _ = select_primitive_for_scene(mem_scene, mem_code)
    assert prim == "memory_state" and conf == "high"
    mem_dir = build_deterministic_direction(mem_scene, tmp_path)
    assert mem_dir.primitive == "memory_state"
    assert validate_direction(mem_dir, repo_dir=tmp_path) == []
    assert len(mem_dir.payload.steps) >= 2

    # 3. magic_code from multi-stage builder pattern
    mag_file = tmp_path / "builder.py"
    mag_code = (
        "def step_one(x):\n"
        "    return x + 1\n\n"
        "def step_two(y):\n"
        "    return y * 2\n"
    )
    mag_file.write_text(mag_code, encoding="utf-8")
    mag_scene = _make_scene("s_mag", "Build Transform Pipeline", "builder.py", 5, objective="Construct step by step")
    prim, _, _ = select_primitive_for_scene(mag_scene, mag_code)
    assert prim == "magic_code"
    mag_dir = build_deterministic_direction(mag_scene, tmp_path)
    assert mag_dir.primitive == "magic_code"
    assert validate_direction(mag_dir, repo_dir=tmp_path) == []

    # 4. diff_evolution from before/after code
    diff_scene = _make_scene(
        "s_diff",
        "Fix Race Condition",
        "builder.py",
        5,
        visual_brief={"before_code": "x = 1", "after_code": "with lock:\n    x = 1"},
    )
    diff_dir = build_deterministic_direction(diff_scene, tmp_path)
    assert diff_dir.primitive == "diff_evolution"
    assert validate_direction(diff_dir, repo_dir=tmp_path) == []


def test_word_anchored_sub_events_snap_to_spoken_words() -> None:
    words = [
        WordTiming(word="First", start_ms=100, end_ms=400),
        WordTiming(word="initialize", start_ms=1500, end_ms=2000),   # frame 45
        WordTiming(word="process", start_ms=3100, end_ms=3500),      # frame 93
        WordTiming(word="return", start_ms=4600, end_ms=5000),       # frame 138
    ]
    track = SceneTimingTrack(scene_id="s1", fps=30, duration_ms=6000, words=words)
    subs = build_word_anchored_sub_events(
        0,
        179,
        highlight_lines=[1, 2, 3, 4],
        timing_track=track,
        fps=30,
    )
    assert len(subs) >= 3
    assert subs[0].startFrame == 0
    assert subs[-1].endFrame == 179
    # Verify split points snapped to actual WordTiming start_frames
    assert subs[1].startFrame in (45, 93, 138)


def test_sandboxed_trace_and_observed_memory_state(tmp_path: Path) -> None:
    from src.curriculum.v2_builders import should_use_manim
    from src.trace.python_tracer import run_sandboxed_trace

    script = tmp_path / "algo.py"
    script.write_text(
        "def accumulate(n):\n"
        "    total = 0\n"
        "    items = []\n"
        "    for i in range(n):\n"
        "        total += i\n"
        "        items.append(total)\n"
        "    return total\n\n"
        "if __name__ == '__main__':\n"
        "    accumulate(3)\n",
        encoding="utf-8",
    )
    trace = run_sandboxed_trace(tmp_path, script, timeout_sec=5.0)
    assert trace is not None
    assert len(trace.events) >= 1

    scene = _make_scene("s_obs", "Accumulate Cache State", "algo.py", 7, objective="Track loop state")
    direction = build_deterministic_direction(scene, tmp_path, observed_trace=trace)
    assert direction.primitive == "memory_state"
    assert direction.provenance == "observed"
    assert validate_direction(direction, repo_dir=tmp_path) == []

    math_scene = _make_scene("s_math", "Gradient Descent & Matrix Backprop", "algo.py", 7)
    assert should_use_manim(math_scene) is True
    assert should_use_manim(scene) is False

