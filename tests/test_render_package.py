from pathlib import Path

from src.composer.render_package import export_render_package, verify_render_package, compose_from_batches
from src.config import ChapterPlan, CoursePlan, SceneSpec
import json


def test_export_render_package_excludes_secrets_and_verifies_checksums(tmp_path: Path) -> None:
    proj = tmp_path / "output" / "DemoProj"
    (proj / "audio").mkdir(parents=True)
    (proj / "video").mkdir(parents=True)
    (proj / ".remotion_bundle").mkdir(parents=True)

    plan = CoursePlan(
        project_name="DemoProj",
        repo_url="https://github.com/user/DemoProj",
        commit_sha="deadbeef",
        title="DemoProj",
        overview_summary="Demo",
        chapters=[
            ChapterPlan(
                chapter_id="ch01",
                order=1,
                title="Ch1",
                summary="Summary",
                scenes=[
                    SceneSpec(
                        scene_id="s01",
                        chapter_id="ch01",
                        title="Scene 1",
                        learning_objective="Obj",
                        renderer="remotion_code",
                        scene_kind="overview",
                        narration_script="Hello",
                    )
                ],
            )
        ],
    )
    (proj / "course_plan.json").write_text(plan.model_dump_json(indent=2), encoding="utf-8")
    (proj / "audio" / "s01.mp3").write_bytes(b"mp3data")
    (proj / "audio" / ".env").write_text("LLM_API_KEY=should_never_copy", encoding="utf-8")
    (proj / "video" / "s01_v2_props.json").write_text('{"sceneId": "s01"}', encoding="utf-8")
    (proj / ".remotion_bundle" / "index.html").write_text("<html></html>", encoding="utf-8")

    pkg = export_render_package(proj, quality="studio")
    assert (pkg / "course_plan.json").is_file()
    assert (pkg / "audio" / "s01.mp3").is_file()
    assert not (pkg / "audio" / ".env").exists()
    assert (pkg / "video" / "s01_v2_props.json").is_file()
    assert (pkg / ".remotion_bundle" / "index.html").is_file()
    assert verify_render_package(pkg) == []


def test_render_from_package_deduplicates_scene_ids(tmp_path: Path, monkeypatch) -> None:
    import src.composer.render_package as rp

    proj = tmp_path / "output" / "DemoDup"
    (proj / "audio").mkdir(parents=True)
    (proj / "video").mkdir(parents=True)

    dup_scene = lambda dur: SceneSpec(
        scene_id="ch01_s00_repo_overview",
        chapter_id="ch01",
        title="Overview",
        learning_objective="Obj",
        renderer="remotion_code",
        scene_kind="overview",
        narration_script="Hello",
        duration_sec=dur,
    )
    plan = CoursePlan(
        project_name="DemoDup",
        repo_url="https://github.com/user/DemoDup",
        commit_sha="deadbeef",
        title="DemoDup",
        overview_summary="Demo",
        chapters=[
            ChapterPlan(
                chapter_id="ch01",
                order=1,
                title="Ch1",
                summary="Summary",
                scenes=[dup_scene(12.0), dup_scene(15.0)],
            )
        ],
    )
    (proj / "course_plan.json").write_text(plan.model_dump_json(indent=2), encoding="utf-8")
    (proj / "video" / "ch01_s00_repo_overview_v2_props.json").write_text('{"sceneId": "ch01_s00_repo_overview"}', encoding="utf-8")
    pkg = rp.export_render_package(proj)

    captured = {}
    monkeypatch.setattr(rp, "run_remotion_render", lambda props, out_mp4, **kw: out_mp4.write_bytes(b"mp4") and out_mp4 or out_mp4)
    def fake_compose(p, out_dir):
        captured["scenes"] = [s.scene_id for ch in p.chapters for s in ch.scenes]
        return out_dir / "course.mp4"
    monkeypatch.setattr(rp, "compose_course_video", fake_compose)

    rp.render_from_package(pkg)
    assert captured["scenes"] == ["ch01_s00_repo_overview"]

    # Test chapter range filtering
    # Create a package with 3 chapters
    multi_proj = tmp_path / "output" / "MultiChapters"
    (multi_proj / "audio").mkdir(parents=True)
    (multi_proj / "video").mkdir(parents=True)
    plan_multi = CoursePlan(
        project_name="MultiChapters",
        repo_url="https://github.com/user/MultiChapters",
        commit_sha="abc123",
        title="MultiChapters",
        overview_summary="Multi",
        chapters=[
            ChapterPlan(chapter_id="ch01", order=1, title="Ch1", summary="", scenes=[SceneSpec(scene_id="s01", chapter_id="ch01", title="Scene1", learning_objective="", renderer="remotion_code", scene_kind="overview", narration_script="")]),
            ChapterPlan(chapter_id="ch02", order=2, title="Ch2", summary="", scenes=[SceneSpec(scene_id="s02", chapter_id="ch02", title="Scene2", learning_objective="", renderer="remotion_code", scene_kind="overview", narration_script="")]),
            ChapterPlan(chapter_id="ch03", order=3, title="Ch3", summary="", scenes=[SceneSpec(scene_id="s03", chapter_id="ch03", title="Scene3", learning_objective="", renderer="remotion_code", scene_kind="overview", narration_script="")]),
        ],
    )
    (multi_proj / "course_plan.json").write_text(plan_multi.model_dump_json(indent=2), encoding="utf-8")
    # Add props and render dummy files
    for i in ["s01", "s02", "s03"]:
        (multi_proj / "video" / f"{i}_v2_props.json").write_text('{"sceneId": "' + i + '"}', encoding="utf-8")
        (multi_proj / "video" / f"{i}_v2.mp4").write_bytes(b"mp4data")
    pkg_multi = export_render_package(multi_proj)
    # Test real render_from_package with mocked run_remotion_render & compose_course_video
    rendered_sids: list[str] = []

    def fake_remotion(props_path, out_mp4, **kwargs):
        out_mp4.write_bytes(b"mp4data")
        rendered_sids.append(out_mp4.stem.replace("_v2", ""))
        return out_mp4

    def fake_compose_pkg(c_plan, c_dir):
        out = c_dir / "course.mp4"
        out.write_bytes(b"composed")
        return out

    monkeypatch.setattr(rp, "run_remotion_render", fake_remotion)
    monkeypatch.setattr(rp, "compose_course_video", fake_compose_pkg)

    # Test start_chapter=2, end_chapter=2, skip_compose=True
    rendered_sids.clear()
    pkg_range = export_render_package(multi_proj)
    rp.render_from_package(pkg_range, start_chapter=2, end_chapter=2, skip_compose=True)
    assert rendered_sids == ["s02"]
    assert not (pkg_range / "course.mp4").exists()
    batch_range = json.loads((pkg_range / "batch_manifest.json").read_text())
    assert batch_range["start_chapter"] == 2
    assert batch_range["end_chapter"] == 2
    assert batch_range["expected_scene_ids"] == ["s02"]
    assert (pkg_range / "video" / "s02_v2.mp4").is_file()
    assert not (pkg_range / "video" / "s01_v2.mp4").exists()
    # Test compose_from_batches validation
    batch1_dir = tmp_path / "batch1"
    batch1_dir.mkdir(parents=True)
    batch2_dir = tmp_path / "batch2"
    batch2_dir.mkdir(parents=True)
    # Create mock MP4s and manifests
    for sid in ["s01", "s02"]:
        (batch1_dir / f"{sid}_v2.mp4").write_bytes(b"mp4")
        manifest1 = {"rendered_scenes": [{"scene_id": sid, "video_path": f"{sid}_v2.mp4"}]}
        (batch1_dir / "batch_manifest.json").write_text(json.dumps(manifest1, indent=2))
    for sid in ["s02", "s03"]:
        (batch2_dir / f"{sid}_v2.mp4").write_bytes(b"mp4")
        manifest2 = {"rendered_scenes": [{"scene_id": sid, "video_path": f"{sid}_v2.mp4"}]}
        (batch2_dir / "batch_manifest.json").write_text(json.dumps(manifest2, indent=2))
    # Should succeed when all scenes present across batches
    def fake_compose_batches(c_plan, c_dir):
        out = c_dir / "course.mp4"
        out.write_bytes(b"composed")
        return out
    monkeypatch.setattr(rp, "compose_course_video", fake_compose_batches)
    composed = compose_from_batches(pkg_multi, [batch1_dir, batch2_dir], tmp_path / "output" / "composed.mp4")
    assert composed.is_file()
    # Test missing scene raises FileNotFoundError
    batch_missing_dir = tmp_path / "batch_missing"
    batch_missing_dir.mkdir(parents=True)
    (batch_missing_dir / "s01_v2.mp4").write_bytes(b"mp4")
    (batch_missing_dir / "batch_manifest.json").write_text('{"rendered_scenes": [{"scene_id": "s01", "video_path": "s01_v2.mp4"}]}')
    try:
        compose_from_batches(pkg_multi, [batch_missing_dir], tmp_path / "output" / "missing.mp4")
        assert False, "Expected FileNotFoundError"
    except FileNotFoundError as e:
        assert "s02" in str(e) or "s03" in str(e)

