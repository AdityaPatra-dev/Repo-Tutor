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
