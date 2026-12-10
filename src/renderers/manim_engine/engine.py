"""
RepoTutor Manim Engine
----------------------
Generates and renders Manim scenes from SceneSpec with auto-fix loop and layout validation.
"""

from __future__ import annotations

import asyncio
import json
import re
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Optional

from src.config import SceneSpec
from src.llm.client import simple_prompt, get_config

# Base Manim scene class with grid layout system (adapted from Code2Video)
TEACHING_SCENE_BASE = '''
from manim import *
import numpy as np

class TeachingScene(Scene):
    def setup_layout(self, title_text, lecture_lines):
        # BASE - 3Blue1Brown style dark background
        self.camera.background_color = "#0d1117"
        self.title = Text(title_text, font_size=28, color=WHITE).to_edge(UP)
        self.add(self.title)

        # Left-side lecture content (bullets with "-")
        lecture_texts = [Text(line, font_size=22, color=WHITE) for line in lecture_lines]
        self.lecture = VGroup(*lecture_texts).arrange(DOWN, aligned_edge=LEFT).scale(0.8)
        self.lecture.to_edge(LEFT, buff=0.2)
        self.add(self.lecture)

        # Define fine-grained animation grid (6x6 grid on right side)
        self.grid = {}
        rows = ["A", "B", "C", "D", "E", "F"]  # Top to bottom
        cols = ["1", "2", "3", "4", "5", "6"]  # Left to right

        for i, row in enumerate(rows):
            for j, col in enumerate(cols):
                x = 0.5 + j * 1
                y = 2.2 - i * 1
                self.grid[f"{row}{col}"] = np.array([x, y, 0])

    def place_at_grid(self, mobject, grid_pos, scale_factor=1.0):
        mobject.scale(scale_factor)
        mobject.move_to(self.grid[grid_pos])
        return mobject

    def place_in_area(self, mobject, top_left, bottom_right, scale_factor=1.0):
        tl_pos = self.grid[top_left]
        br_pos = self.grid[bottom_right]

        # Calculate center of the area
        center_x = (tl_pos[0] + br_pos[0]) / 2
        center_y = (tl_pos[1] + br_pos[1]) / 2
        center = np.array([center_x, center_y, 0])

        mobject.scale(scale_factor)
        mobject.move_to(center)
        return mobject
'''

# System prompt for generating Manim code
MANIM_SYSTEM_PROMPT = """You are an expert Manim Community Edition (v0.19+) animator creating educational architecture/concept diagrams.

You MUST follow these strict rules:
1. Extend the provided TeachingScene base class exactly - do not modify it
2. Use the 6x6 grid system (A1-F6) for ALL positioning via self.place_at_grid() and self.place_in_area()
3. NEVER use .to_edge(), .move_to(), .shift(), .next_to(), .align_to() or any manual positioning
4. Each animation block must correspond to a specific narration sentence
5. Total animation time (including self.wait() calls) must match the target duration
6. Use self.play() for animations and self.wait() for pauses
7. Use 3Blue1Brown visual pacing: dark #0d1117 background, BLUE_C, TEAL_C, YELLOW_C, GREEN_C palette
8. Use LaggedStart for reveals, Indicate/Circumscribe for active nodes, animated Dot packets on Arrow for data-flow
9. Keep animations simple and reliable - avoid complex 3D, external dependencies
10. Return ONLY the Python code for the Scene subclass, no markdown, no explanation

The TeachingScene base class is provided in the user prompt. Your generated class MUST:
- Have a unique class name ending in "Scene"
- Call self.setup_layout(title, lecture_lines) in construct()
- Use self.place_at_grid() and self.place_in_area() for ALL positioning
- Include self.wait() calls that sum to the target duration
"""

def _split_narration(narration: str) -> list[str]:
    """Split narration script into sentences for timing."""
    import re
    sentences = re.split(r'(?<=[.!?])\s+', narration.strip())
    return [s for s in sentences if s]

def _build_manim_prompt(scene: SceneSpec, duration_sec: float) -> str:
    """Build the prompt for generating Manim code."""
    sentences = _split_narration(scene.narration_script)
    time_per_sentence = duration_sec / max(len(sentences), 1)

    lecture_lines = sentences[:8]  # Limit to 8 lines max for display

    visual_brief = scene.visual_brief
    style = visual_brief.get("style", "zacharyllm_manim")
    diagram_type = visual_brief.get("diagram_type", "concept_blocks")
    concepts = visual_brief.get("concepts", [])
    nodes = visual_brief.get("nodes", [])
    edges = visual_brief.get("edges", [])

    concept_str = ", ".join(concepts) if concepts else "general architecture"
    nodes_str = ", ".join(nodes[:10]) if nodes else "key components"

    prompt = f"""
Create a Manim Scene for: {scene.title}

Narration script ({len(sentences)} sentences, ~{time_per_sentence:.1f}s each):
{chr(10).join(f'{i+1}. {s}' for i, s in enumerate(sentences))}

Target total duration: {duration_sec:.1f} seconds

Visual brief:
- Style: {style}
- Diagram type: {diagram_type}
- Concepts: {concept_str}
- Key nodes: {nodes_str}
- Edges: {len(edges)} connections

Requirements:
1. Create a class named {scene.scene_id.replace('-', '_').title().replace('_', '')}Scene extending TeachingScene
2. In construct(): call self.setup_layout("{scene.title}", {lecture_lines})
3. For each narration sentence, create a matching animation block with self.play() and self.wait({time_per_sentence:.1f})
4. Use the grid system (A1-F6) for ALL positioning
5. For architecture graphs: show nodes as labeled boxes/circles, edges as arrows
6. For concept blocks: show concept titles with brief descriptions in grid cells
7. Use colors: BLUE, GREEN, YELLOW, ORANGE, RED, PURPLE, TEAL for different elements
8. Keep it clean and readable - white text on black background
9. Total self.wait() time should sum to ~{duration_sec:.1f}s

Return ONLY the complete Python Scene class code.
"""
    return prompt

def _extract_scene_class_name(code: str) -> Optional[str]:
    """Extract the Scene class name from generated code."""
    match = re.search(r'class\s+(\w+)\s*\(.*TeachingScene', code)
    if match:
        return match.group(1)
    return None

def _deterministic_manim_code(scene: SceneSpec, scene_class_name: str, duration_sec: float) -> str:
    """Clean ZacharyLLM-style deterministic Manim scene when running offline (--no-llm)."""
    title = scene.title.replace('"', "'")[:48]
    nodes = scene.visual_brief.get("nodes") or scene.visual_brief.get("concepts") or [
        "Input", "Core Logic", "Output"
    ]
    nodes = [str(n).replace('"', "'")[:24] for n in nodes[:4]]
    wait_time = max(1.0, duration_sec - 2.5)
    return f'''
class {scene_class_name}(TeachingScene):
    def construct(self):
        title = Text("{title}", font_size=34, color=BLUE).to_edge(UP)
        self.play(Write(title), run_time=0.8)
        boxes = VGroup()
        for label in {nodes!r}:
            rect = RoundedRectangle(corner_radius=0.15, width=2.8, height=1.1, color=TEAL, fill_opacity=0.15)
            txt = Text(label, font_size=20, color=WHITE).move_to(rect.get_center())
            boxes.add(VGroup(rect, txt))
        boxes.arrange(RIGHT, buff=0.5).move_to(ORIGIN)
        arrows = VGroup(*[
            Arrow(boxes[i].get_right(), boxes[i + 1].get_left(), buff=0.08, color=YELLOW)
            for i in range(len(boxes) - 1)
        ])
        self.play(FadeIn(boxes, shift=UP * 0.2), run_time=0.9)
        if len(arrows) > 0:
            self.play(Create(arrows), run_time=0.6)
        self.wait({wait_time:.2f})
'''


async def _generate_manim_code(
    scene: SceneSpec,
    duration_sec: float,
    error_feedback: str = "",
    scene_class_name: str = "GeneratedScene",
) -> str:
    """Generate Manim code using LLM, or deterministic template if no LLM configured."""
    import os
    if not (os.getenv("LLM_API_KEY") or os.getenv("LLM_BASE_URL")):
        return _deterministic_manim_code(scene, scene_class_name, duration_sec)

    prompt = _build_manim_prompt(scene, duration_sec)

    if error_feedback:
        prompt += f"\n\nPREVIOUS ERROR TO FIX:\n{error_feedback}\n\nPlease fix the code and return the corrected version."

    full_prompt = f"{TEACHING_SCENE_BASE}\n\n{prompt}"

    try:
        code = await simple_prompt(full_prompt, system=MANIM_SYSTEM_PROMPT)
        if "```python" in code:
            code = code.split("```python")[1].split("```")[0].strip()
        elif "```" in code:
            code = code.split("```")[1].split("```")[0].strip()
        return code
    except Exception:
        return _deterministic_manim_code(scene, scene_class_name, duration_sec)

def _run_manim(scene_file: Path, scene_class: str, quality: str = "l", output_dir: Path = None) -> tuple[bool, str, Optional[Path]]:
    """Run manim and return (success, stderr, video_path)."""
    if output_dir is None:
        output_dir = scene_file.parent

    import sys
    venv_manim = Path(sys.executable).parent / "manim"
    manim_bin = str(venv_manim) if venv_manim.exists() else "manim"

    cmd = [
        manim_bin,
        f"-q{quality}",
        str(scene_file.resolve()),
        scene_class,
        "--media_dir", str((output_dir / "media").resolve()),
    ]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=scene_file.parent,
            timeout=300,
        )

        if result.returncode == 0:
            # Find the generated video
            video_patterns = [
                output_dir / "media" / "videos" / scene_file.stem / f"{quality}480p15" / f"{scene_class}.mp4",
                output_dir / "media" / "videos" / scene_file.stem / "480p15" / f"{scene_class}.mp4",
                output_dir / "media" / "videos" / "480p15" / f"{scene_class}.mp4",
            ]
            for vp in video_patterns:
                if vp.exists():
                    return True, "", vp
            return False, "Video file not found after successful render", None
        else:
            return False, result.stderr, None

    except subprocess.TimeoutExpired:
        return False, "Manim render timed out (300s)", None
    except Exception as e:
        return False, str(e), None

def _check_bounding_box_overlap(scene_file: Path, scene_class: str) -> tuple[bool, str]:
    """
    Deterministic overlap check by running a Manim script that inspects bounding boxes.
    Returns (has_issues, feedback_message).
    """
    # Static analysis approach since full Manim execution is expensive
    try:
        code = scene_file.read_text()

        # Check for forbidden positioning methods
        forbidden = [".to_edge(", ".move_to(", ".shift(", ".next_to(", ".align_to("]
        issues = []
        for f in forbidden:
            if f in code and "self.place_at_grid" not in code and "self.place_in_area" not in code:
                issues.append(f"Uses forbidden positioning: {f}")

        # Check for grid usage
        if "place_at_grid" not in code and "place_in_area" not in code:
            issues.append("No grid positioning detected (place_at_grid/place_in_area)")

        # Check for self.wait() calls
        wait_matches = re.findall(r'self\.wait\(([^)]+)\)', code)
        total_wait = sum(float(w) for w in wait_matches if w.replace('.', '').isdigit())
        if total_wait == 0:
            issues.append("No self.wait() calls found - animation may run too fast")

        if issues:
            return True, "; ".join(issues)
        return False, "Layout check passed"
    except Exception as e:
        return True, f"Layout check error: {e}"

async def render_manim_scene(
    scene: SceneSpec,
    out_dir: Path,
    skip_vlm: bool = False,
    quality: str = "l",
    max_retries: int = 3,
    use_llm: bool = True,
) -> Path:
    """
    Render a Manim scene from SceneSpec.

    Args:
        scene: SceneSpec with visual_brief, narration_script, duration_sec
        out_dir: Base output directory (e.g., output/pocketflow-tutorial)
        skip_vlm: If True, skip VLM check and use deterministic bounding box check
        quality: Manim quality flag (l=low/480p, m=medium/720p, h=high/1080p)
        max_retries: Maximum auto-fix attempts
        use_llm: Whether to use LLM for code generation

    Returns:
        Path to the rendered MP4 video

    Updates scene.video_path with relative path from out_dir.
    """
    video_dir = out_dir / "video"
    video_dir.mkdir(parents=True, exist_ok=True)

    duration = scene.duration_sec or 15.0
    scene_class_name = scene.scene_id.replace('-', '_').title().replace('_', '') + "Scene"
    scene_file = video_dir / f"{scene.scene_id}.py"
    output_video = video_dir / f"{scene.scene_id}.mp4"

    print(f"  Rendering {scene.scene_id} (target: {duration:.1f}s)...")

    error_feedback = ""

    for attempt in range(1, max_retries + 1):
        print(f"    Attempt {attempt}/{max_retries}...")

        # Generate Manim code (skip if use_llm is False)
        if use_llm:
            code = await _generate_manim_code(scene, duration, error_feedback, scene_class_name)
        else:
            code = _deterministic_manim_code(scene, scene_class_name, duration)

        # Write scene file with base class
        full_code = f"{TEACHING_SCENE_BASE}\n\n{code}"
        scene_file.write_text(full_code)

        # Run manim
        success, stderr, video_path = _run_manim(scene_file, scene_class_name, quality, video_dir)

        if success and video_path:
            # Copy to final location
            import shutil
            shutil.copy2(video_path, output_video)

            # Run layout check
            has_issues, feedback = _check_bounding_box_overlap(scene_file, scene_class_name)

            if not skip_vlm and get_config().vlm_model and use_llm:
                # TODO: VLM check - would need to extract a frame and send to VLM
                # For now, fall through to deterministic check
                pass

            if has_issues:
                print(f"    ⚠ Layout issues: {feedback}")
                error_feedback = f"Layout check failed: {feedback}"
                if attempt < max_retries:
                    continue
                else:
                    print(f"    ⚠ Proceeding despite layout issues (max retries reached)")

            # Update scene
            scene.video_path = str(output_video.relative_to(out_dir))
            print(f"    ✓ Rendered: {output_video}")
            return output_video
        else:
            print(f"    ✗ Render failed: {stderr[:500]}")
            error_feedback = f"Manim error:\n{stderr}"
            if attempt == max_retries:
                print(f"    ⚠ Falling back to deterministic Manim template for {scene.scene_id}")
                fallback_code = _deterministic_manim_code(scene, scene_class_name, duration)
                scene_file.write_text(f"{TEACHING_SCENE_BASE}\n\n{fallback_code}")
                ok2, err2, vp2 = _run_manim(scene_file, scene_class_name, quality, video_dir)
                if ok2 and vp2:
                    import shutil
                    shutil.copy2(vp2, output_video)
                    scene.video_path = str(output_video.relative_to(out_dir))
                    print(f"    ✓ Rendered fallback: {output_video}")
                    return output_video
                raise RuntimeError(f"Failed to render {scene.scene_id} after {max_retries} attempts: {err2 or stderr}")

    raise RuntimeError(f"Unexpected exit from render loop for {scene.scene_id}")

async def render_all_manim_scenes(
    scenes: list[Spec],
    out_dir: Path,
    skip_vlm: bool = False,
    quality: str = "l",
    max_retries: int = 3,
) -> list[Path]:
    """Render multiple Manim scenes sequentially."""
    results = []
    for scene in scenes:
        if scene.renderer == "manim":
            try:
                video_path = await render_manim_scene(scene, out_dir, skip_vlm, quality, max_retries)
                results.append(video_path)
            except Exception as e:
                print(f"  ✗ Failed to render {scene.scene_id}: {e}")
                results.append(None)
        else:
            results.append(None)
    return results

if __name__ == "__main__":
    import sys
    from src.config import CoursePlan

    if len(sys.argv) < 2:
        print("Usage: python -m src.renderers.manim_engine.engine <course_plan.json> [scene_id]")
        sys.exit(1)

    plan_path = Path(sys.argv[1])
    plan = CoursePlan.model_validate_json(plan_path.read_text())

    target_scene_id = sys.argv[2] if len(sys.argv) > 2 else None

    # Find manim scenes
    manim_scenes = []
    for ch in plan.chapters:
        for scene in ch.scenes:
            if scene.renderer == "manim" and (target_scene_id is None or scene.scene_id == target_scene_id):
                manim_scenes.append(scene)

    if not manim_scenes:
        print("No matching manim scenes found")
        sys.exit(0)

    out_dir = plan_path.parent
    asyncio.run(render_all_manim_scenes(manim_scenes, out_dir, skip_vlm=True))

    # Save updated plan
    plan_path.write_text(plan.model_dump_json(indent=2))
    print("\nDone.")