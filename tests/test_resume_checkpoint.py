import asyncio
import json
from pathlib import Path

from src.audio.word_sync import WordTiming
from src.config import ChapterPlan, CoursePlan, RepoKnowledgeBase, SceneSpec
from src.cli import _atomic_write_text, _run_pipeline


def test_atomic_write_text(tmp_path: Path):
    target = tmp_path / "course_plan.json"
    _atomic_write_text(target, '{"ok": true}')
    assert target.read_text(encoding="utf-8") == '{"ok": true}'
    assert not target.with_suffix(".json.tmp").exists()


def test_pipeline_resumes_codesign_and_segcache(tmp_path: Path, monkeypatch):
    repo_dir = tmp_path / "demo_repo"
    repo_dir.mkdir()
    (repo_dir / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")

    out_dir = tmp_path / "out"
    proj_out = out_dir / "demo_repo"
    proj_out.mkdir(parents=True)

    kb = RepoKnowledgeBase(
        repo_url=str(repo_dir),
        commit_sha="abc1234",
        project_name="demo_repo",
        tech_stack=["Python"],
        entry_points=["app.py"],
        files=[],
    )
    (proj_out / "knowledge_base.json").write_text(kb.model_dump_json(indent=2), encoding="utf-8")

    s1 = SceneSpec(
        scene_id="ch01_s01",
        chapter_id="ch01",
        title="Scene 1",
        learning_objective="Understand overview",
        renderer="remotion_code",
        scene_kind="overview",
        narration_script="First scene narration.",
        visual_brief={},
    )
    s2 = SceneSpec(
        scene_id="ch01_s02",
        chapter_id="ch01",
        title="Scene 2",
        learning_objective="Understand main",
        renderer="remotion_code",
        scene_kind="code_walkthrough",
        narration_script="Second scene narration.",
        visual_brief={},
    )
    plan = CoursePlan(
        project_name="demo_repo",
        repo_url=str(repo_dir),
        commit_sha="abc1234",
        title="Demo Course",
        chapters=[ChapterPlan(chapter_id="ch01", title="Intro", order=1, summary="Intro summary", scenes=[s1, s2])],
    )
    plan_path = proj_out / "course_plan.json"
    plan_path.write_text(plan.model_dump_json(indent=2), encoding="utf-8")

    # Fail if Phase 2 tries to re-ingest when knowledge_base.json already exists
    monkeypatch.setattr(
        "src.cli.build_knowledge_base",
        lambda *a, **kw: (_ for _ in ()).throw(AssertionError("should resume knowledge_base.json")),
    )

    codesign_calls: list[str] = []
    fail_on_s2 = True

    async def fake_codesign(scene: SceneSpec, repo_dir_arg: Path, kb=None):
        codesign_calls.append(scene.scene_id)
        if fail_on_s2 and scene.scene_id == "ch01_s02":
            raise KeyboardInterrupt("simulated ctrl-c")
        scene.visual_brief["codesigned"] = {
            "segments": [
                {"spoken_text": f"Hello from {scene.scene_id}.", "visual_cue": "focus main"}
            ]
        }

    async def fake_synth_course_audio(p: CoursePlan, odir: Path, voice: str = "en-US-AndrewNeural"):
        audio_dir = odir / p.project_name / "audio"
        audio_dir.mkdir(parents=True, exist_ok=True)
        for ch in p.chapters:
            for sc in ch.scenes:
                mp3 = audio_dir / f"{sc.scene_id}.mp3"
                mp3.write_bytes(b"ID3")
                sc.audio_path = str(mp3.relative_to(odir))
                sc.duration_sec = 2.0
        return p

    seg_calls: list[int] = []

    async def fake_seg_audio(seg_texts, output_mp3: Path, voice: str = "en-US-AndrewNeural", fps: int = 30):
        seg_calls.append(len(seg_texts))
        output_mp3.parent.mkdir(parents=True, exist_ok=True)
        output_mp3.write_bytes(b"ID3SEG")
        return [(0, 60)], 2000, [WordTiming(word="Hello", start_ms=0, end_ms=500)]

    monkeypatch.setattr("src.cli.codesign_scene_async", fake_codesign)
    monkeypatch.setattr("src.cli.synthesize_course_audio", fake_synth_course_audio)
    monkeypatch.setattr("src.cli.synthesize_segmented_audio", fake_seg_audio)
    monkeypatch.setattr("src.cli.bundle_remotion", lambda *a, **kw: None)
    monkeypatch.setattr("src.composer.render_package.export_render_package", lambda *a, **kw: proj_out / "render_package")

    # Run 1: interrupted on ch01_s02 — ch01_s01 MUST already be saved to course_plan.json
    try:
        asyncio.run(_run_pipeline(str(repo_dir), out_dir, no_llm=False, v2=True, resume=True, prepare_only=True))
    except KeyboardInterrupt:
        pass

    saved = CoursePlan.model_validate_json(plan_path.read_text(encoding="utf-8"))
    assert "codesigned" in saved.chapters[0].scenes[0].visual_brief
    assert "codesigned" not in saved.chapters[0].scenes[1].visual_brief

    # Run 2: resume=True should skip ch01_s01 and only call codesign for ch01_s02
    fail_on_s2 = False
    codesign_calls.clear()
    asyncio.run(_run_pipeline(str(repo_dir), out_dir, no_llm=False, v2=True, resume=True, prepare_only=True))
    assert codesign_calls == ["ch01_s02"]
    assert len(seg_calls) == 2

    # Run 3: resume=True again should skip Phase 4B segmented audio via _segcache.json
    seg_calls.clear()
    codesign_calls.clear()
    asyncio.run(_run_pipeline(str(repo_dir), out_dir, no_llm=False, v2=True, resume=True, prepare_only=True))
    assert codesign_calls == []
    assert seg_calls == []
    assert (proj_out / "audio" / "ch01_s01_segcache.json").is_file()
