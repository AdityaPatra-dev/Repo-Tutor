#!/usr/bin/env python3
"""Test script to verify the planner upgrade with use_llm=True"""

import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock, patch, MagicMock
from typing import Any

# Add the src directory to the path
import sys
sys.path.insert(0, str(Path(__file__).parent / "src"))

from src.config import (
    ChapterPlan,
    CoursePlan,
    EvidenceRef,
    RepoKnowledgeBase,
    SceneSpec,
    SymbolInfo,
)
from src.curriculum.planner import build_course_plan
from src.llm.client import simple_prompt


class MockSymbolInfo:
    def __init__(self, name, kind, file_path, start_line, end_line, evidence_summary=""):
        self.name = name
        self.kind = kind
        self.file_path = file_path
        self.start_line = start_line
        self.end_line = end_line
        self.evidence_summary = evidence_summary


class MockRepoKnowledgeBase:
    def __init__(self):
        self.project_name = "TestProject"
        self.repo_url = "https://github.com/test/repo"
        self.commit_sha = "abc123"
        self.tech_stack = ["Python", "FastAPI"]
        self.entry_points = [
            "app/main.py",
            "README.md"
        ]
        self.setup_commands = ["pip install -r requirements.txt"]
        self.test_commands = ["pytest"]
        self.files = [
            MagicMock(path="app/main.py"),
            MagicMock(path="README.md")
        ]
        self.top_symbols = [
            MockSymbolInfo("UserController", "class", "app/controllers.py", 1, 50, "Main user handler"),
            MockSymbolInfo("Database", "class", "app/database.py", 1, 30, "Database connection"),
            MockSymbolInfo("APIError", "class", "app/exceptions.py", 1, 20, "API error handling"),
        ]
        self.graph_edges = ["UserController -> Database", "Database -> APIError"]


def create_mock_llm_response() -> str:
    """Create a realistic LLM response that should be parsed as JSON"""
    return json.dumps([
        {
            "chapter_id": "ch01_overview",
            "order": 1,
            "title": "Big Picture & Architecture of TestProject",
            "summary": "Purpose, entry points, and how the core modules of TestProject connect.",
            "scenes": [
                {
                    "scene_id": "ch01_s01_overview",
                    "chapter_id": "ch01_overview",
                    "title": "What TestProject Does & System Map",
                    "learning_objective": "Understand the high-level architecture of TestProject.",
                    "renderer": "manim",
                    "scene_kind": "architecture",
                    "narration_script": "Welcome to TestProject. In this course, we'll trace how the codebase works from its entry points (app/main.py, README.md) through its most central components. Notice how the modules depend on each other in a clear layered flow.",
                    "evidence": [
                        {
                            "file_path": "app/main.py",
                            "start_line": 1,
                            "end_line": 25,
                            "symbol_name": None
                        }
                    ],
                    "visual_brief": {
                        "style": "zacharyllm_manim",
                        "diagram_type": "architecture_graph",
                        "nodes": ["UserController", "Database", "APIError"],
                        "edges": ["UserController -> Database", "Database -> APIError"]
                    }
                }
            ]
        },
        {
            "chapter_id": "ch02_core_abstractions",
            "order": 2,
            "title": "Core Abstractions",
            "summary": "Key concepts and design patterns in TestProject.",
            "scenes": [
                {
                    "scene_id": "ch02_s01_core_abstractions",
                    "chapter_id": "ch02_core_abstractions",
                    "title": "Architectural Patterns",
                    "learning_objective": "Understand the core design patterns of TestProject.",
                    "renderer": "remotion_code",
                    "scene_kind": "code_walkthrough",
                    "narration_script": "Let's explore the core architectural patterns that make TestProject robust and scalable. We'll examine how these abstractions work together.",
                    "evidence": [
                        {
                            "file_path": "app/controllers.py",
                            "start_line": 1,
                            "end_line": 50,
                            "symbol_name": "UserController"
                        }
                    ],
                    "visual_brief": {
                        "mode": "code_editor",
                        "file_path": "app/controllers.py",
                        "highlight_lines": [1, 25]
                    }
                }
            ]
        }
    ])


async def test_planner_with_llm():
    """Test the planner upgrade with use_llm=True"""
    print("Testing planner upgrade with use_llm=True...")

    # Create mock objects
    kb = MockRepoKnowledgeBase()
    repo_dir = Path.cwd() / "test_repo"

    # Mock the simple_prompt function to return our JSON response
    mock_response = create_mock_llm_response()
    with patch('src.llm.client.simple_prompt', new_callable=AsyncMock) as mock_llm:
        mock_llm.return_value = mock_response

        # Set up environment variables to simulate LLM being configured
        with patch.dict('os.environ', {
            'LLM_API_KEY': 'test-key',
            'LLM_BASE_URL': 'http://test-url'
        }):
            # Build the course plan with use_llm=True
            plan = build_course_plan(
                kb=kb,
                repo_dir=repo_dir,
                output_dir="test_output",
                max_chapters=4,
                use_llm=True
            )

            # Verify the plan was created successfully
            assert plan is not None, "Plan should not be None"
            assert isinstance(plan, CoursePlan), "Plan should be a CoursePlan"
            assert plan.project_name == "TestProject", "Project name should match"
            assert len(plan.chapters) >= 2, "Should have at least 2 chapters"

            # Verify chapter structure
            for chapter in plan.chapters:
                assert isinstance(chapter, ChapterPlan), f"Chapter {chapter.chapter_id} should be a ChapterPlan"
                assert chapter.chapter_id, "Chapter should have an ID"
                assert chapter.order > 0, "Chapter should have positive order"
                assert chapter.title, "Chapter should have a title"
                assert chapter.summary, "Chapter should have a summary"
                assert len(chapter.scenes) > 0, "Chapter should have at least one scene"

                # Verify scene structure
                for scene in chapter.scenes:
                    assert isinstance(scene, SceneSpec), f"Scene {scene.scene_id} should be a SceneSpec"
                    assert scene.scene_id, "Scene should have an ID"
                    assert scene.title, "Scene should have a title"
                    assert scene.learning_objective, "Scene should have a learning objective"
                    assert scene.renderer, "Scene should have a renderer"
                    assert scene.scene_kind, "Scene should have a kind"
                    assert scene.narration_script, "Scene should have narration script"
                    assert isinstance(scene.evidence, list), "Scene evidence should be a list"
                    assert scene.visual_brief, "Scene should have visual brief"

                    # Verify visual brief structure
                    vb = scene.visual_brief
                    assert isinstance(vb, dict), "Visual brief should be a dict"
                    assert "style" in vb, "Visual brief should have style"
                    assert "diagram_type" in vb or "mode" in vb, "Visual brief should have diagram_type or mode"

            print(f"✓ Course plan created successfully with {len(plan.chapters)} chapters")
            print(f"✓ Chapters: {[ch.chapter_id for ch in plan.chapters]}")

            # Verify the simple_prompt was called with expected parameters
            mock_llm.assert_called_once()
            call_args = mock_llm.call_args
            assert "prompt" in call_args[1], "Should be called with prompt"
            assert "system" in call_args[1], "Should be called with system"
            assert "temperature" in call_args[1], "Should be called with temperature"

            print("✓ LLM was called with correct parameters")

    print("\n✅ All tests passed! The planner upgrade with use_llm=True is working correctly.")


def test_deterministic_fallback():
    """Test that deterministic fallback works when LLM parsing fails"""
    print("\nTesting deterministic fallback when LLM parsing fails...")

    # Create mock objects
    kb = MockRepoKnowledgeBase()
    repo_dir = Path.cwd() / "test_repo"

    # Mock the simple_prompt to return invalid JSON
    with patch('src.llm.client.simple_prompt', new_callable=AsyncMock) as mock_llm:
        mock_llm.return_value = "Invalid JSON response that cannot be parsed"

        # Set up environment variables to simulate LLM being configured
        with patch.dict('os.environ', {
            'LLM_API_KEY': 'test-key',
            'LLM_BASE_URL': 'http://test-url'
        }):
            # Build the course plan with use_llm=True
            # Should fall back to deterministic plan due to JSON parsing error
            plan = build_course_plan(
                kb=kb,
                repo_dir=repo_dir,
                output_dir="test_output",
                max_chapters=4,
                use_llm=True
            )

            # Verify it fell back to deterministic plan
            assert plan is not None, "Plan should not be None"
            assert isinstance(plan, CoursePlan), "Plan should be a CoursePlan"
            assert plan.project_name == "TestProject", "Project name should match"

            # Deterministic plan should have expected structure
            assert len(plan.chapters) >= 2, "Should have at least 2 chapters from deterministic plan"

            print(f"✓ Deterministic fallback works - created plan with {len(plan.chapters)} chapters")

    print("✅ Deterministic fallback test passed!")


async def test_validation_after_plan():
    """Test that validate_course_plan is called after LLM plan generation"""
    print("\nTesting validation after plan generation...")

    # Mock the validate_course_plan function
    mock_validation = MagicMock(return_value=True)

    # Create mock objects
    kb = MockRepoKnowledgeBase()
    repo_dir = Path.cwd() / "test_repo"

    # Mock the simple_prompt function
    mock_response = create_mock_llm_response()
    with patch('src.curriculum.planner.simple_prompt', new_callable=AsyncMock) as mock_llm:
        mock_llm.return_value = mock_response

        # Mock the validation function
        with patch('src.curriculum.planner.validate_course_plan', mock_validation):
            with patch.dict('os.environ', {
                'FREELLMAPI_API_KEY': 'test-key',
                'FREELLMAPI_BASE_URL': 'http://test-url'
            }):
                # Build the course plan
                plan = build_course_plan(
                    kb=kb,
                    repo_dir=repo_dir,
                    output_dir="test_output",
                    max_chapters=4,
                    use_llm=True
                )

                # Verify validation was called
                mock_validation.assert_called_once()
                validation_call = mock_validation.call_args[0][0]  # First positional argument

                # Verify the validation received a CoursePlan
                assert isinstance(validation_call, CoursePlan), "Validation should receive a CoursePlan"
                assert validation_call.project_name == "TestProject", "Validation should receive correct project"

                print("✓ validate_course_plan was called after plan generation")
                print(f"✓ Validation received plan with {len(validation_call.chapters)} chapters")

    print("✅ Validation test passed!")


if __name__ == "__main__":
    print("=" * 60)
    print("Testing RepoTutor Planner Upgrade with use_llm=True")
    print("=" * 60)

    # Run the tests in sequence
    # Run async test 1
    asyncio.run(test_planner_with_llm())
    # Run sync test 2
    test_deterministic_fallback()
    # Run async test 3
    asyncio.run(test_validation_after_plan())

    print("\n" + "=" * 60)
    print("All tests passed successfully!")
    print("=" * 60)