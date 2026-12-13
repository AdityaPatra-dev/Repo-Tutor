from pathlib import Path

from src.composer.render_package import export_render_package, verify_render_package
from src.config import ChapterPlan, CoursePlan, SceneSpec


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
