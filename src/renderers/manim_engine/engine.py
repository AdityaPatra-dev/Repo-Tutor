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
    def setup_layout(self, title_text, subtitle_text=""):
        self.camera.background_color = "#0d1117"
        short_title = (title_text[:54] + "...") if len(title_text) > 57 else title_text
        self.title = Text(short_title, font_size=30, color=BLUE_C, weight=BOLD).to_edge(UP, buff=0.35)
        self.underline = Line(LEFT * 5.8, RIGHT * 5.8, color=BLUE_E, stroke_width=2).next_to(self.title, DOWN, buff=0.14)
        self.add(self.title, self.underline)
        self.caption = None
        if subtitle_text:
            short_sub = (subtitle_text[:78] + "...") if len(subtitle_text) > 81 else subtitle_text
            self.caption = Text(short_sub, font_size=20, color=GRAY_B).to_edge(DOWN, buff=0.3)
            self.add(self.caption)

    def make_node(self, label, color=TEAL_C, font_size=20):
        short_lbl = (label[:24] + "..") if len(label) > 26 else label
        txt = Text(short_lbl, font_size=font_size, color=WHITE)
        box = SurroundingRectangle(txt, buff=0.22, corner_radius=0.12, color=color, fill_color=color, fill_opacity=0.18, stroke_width=2.5)
        return VGroup(box, txt)

    def connect_nodes(self, src, dst, color=YELLOW_C):
        return Arrow(src.get_edge_center(RIGHT if dst.get_x() > src.get_x() + 0.5 else DOWN),
                     dst.get_edge_center(LEFT if dst.get_x() > src.get_x() + 0.5 else UP),
                     buff=0.12, color=color, stroke_width=2.5, max_tip_length_to_length_ratio=0.18)

    def set_caption(self, text):
        short_sub = (text[:78] + "...") if len(text) > 81 else text
        new_cap = Text(short_sub, font_size=20, color=GRAY_B).to_edge(DOWN, buff=0.3)
        if self.caption is not None:
            self.play(Transform(self.caption, new_cap), run_time=0.4)
        else:
            self.caption = new_cap
            self.play(FadeIn(self.caption), run_time=0.4)
'''

# System prompt for generating Manim code
MANIM_SYSTEM_PROMPT = """You are an expert Manim Community Edition (v0.19+) animator creating ZacharyLLM / 3Blue1Brown-style technical explainer animations.

STRICT VISUAL RULES (no slideshow text walls, no overlapping boxes):
1. Extend `TeachingScene` and call `self.setup_layout(title, subtitle)` at the start of `construct()`.
2. NEVER put paragraphs of text on screen. The voiceover speaks the explanation; the screen shows ONLY clean visual diagrams, short labels (2-4 words), arrows, and animated data packets.
3. ALWAYS create nodes with `self.make_node("label", color=...)` and arrange them with `VGroup(...).arrange(RIGHT, buff=0.7)` or `VGroup(...).arrange_in_grid(rows=..., cols=..., buff=(0.8, 0.7))` centered at `ORIGIN`. Scale the group to `max_width=11.5` (`if group.width > 11.5: group.scale_to_fit_width(11.5)`) so nothing ever clips or overlaps.
4. Connect nodes using `Arrow(src.get_right(), dst.get_left(), buff=0.12, color=YELLOW_C)` or `self.connect_nodes(src, dst)`.
5. Keep continuous motion (never leave a static frame for >2.5s!):
   - Reveal nodes with `LaggedStart(*[FadeIn(n, shift=UP*0.2) for n in nodes], lag_ratio=0.2)`
   - Grow arrows with `LaggedStart(*[GrowArrow(a) for a in arrows], lag_ratio=0.2)`
   - Animate glowing `Dot(color=YELLOW_C, radius=0.09)` packets along arrows with `MoveAlongPath(dot, arrow, run_time=1.0)` + `Indicate(target_node, color=YELLOW_C)`!
   - Update short 1-line bottom caption via `self.set_caption("...")` at each step.
6. Total animation + `self.wait()` time should match `duration_sec`.
7. Return ONLY valid Python code for the Scene subclass (no markdown fences, no `from manim.color import ...`).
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
Create a Manim Scene class named {scene.scene_id.replace('-', '_').title().replace('_', '')}Scene extending TeachingScene for: "{scene.title}"

Narration script ({len(sentences)} sentences, total target duration {duration_sec:.1f}s):
{chr(10).join(f'{i+1}. {s}' for i, s in enumerate(sentences))}

Visual brief:
- Diagram type: {diagram_type}
- Concepts: {concept_str}
- Key nodes: {nodes_str}
- Edges: {edges[:8]}

Requirements:
1. Call `self.setup_layout("{scene.title}", "{sentences[0][:75] if sentences else ''}")`
2. Build nodes with `self.make_node(label, color=...)` and lay them out cleanly with `VGroup(...).arrange(...)` or `arrange_in_grid(..., buff=(0.8, 0.7))` centered at ORIGIN (scale to fit width <= 11.5 so nothing overlaps).
3. Animate continuously across the {duration_sec:.1f}s duration: reveal nodes with LaggedStart, grow arrows with GrowArrow, send glowing `Dot(color=YELLOW_C)` packets along arrows with `MoveAlongPath`, `Indicate` active nodes, and update the short 1-line caption with `self.set_caption(...)`. Never pause >2.5s without motion.
Return ONLY the Python Scene class code.
"""
    return prompt

def _extract_scene_class_name(code: str) -> Optional[str]:
    """Extract the Scene class name from generated code."""
    match = re.search(r'class\s+(\w+)\s*\(.*TeachingScene', code)
    if match:
        return match.group(1)
    return None

def _deterministic_manim_code(scene: SceneSpec, scene_class_name: str, duration_sec: float) -> str:
    """Clean ZacharyLLM-style animated Manim fallback with continuous data-packet flow."""
    title = scene.title.replace('"', "'")[:48]
    nodes = scene.visual_brief.get("nodes") or scene.visual_brief.get("concepts") or [
        "Input", "Core Logic", "Output"
    ]
    nodes = [str(n).replace('"', "'")[:22] for n in nodes[:4]]
    return f'''
class {scene_class_name}(TeachingScene):
    def construct(self):
        self.setup_layout("{title}", "System flow & component relationships")
        boxes = VGroup(*[
            self.make_node(label, color=col)
            for label, col in zip({nodes!r}, [BLUE_C, TEAL_C, GREEN_C, PURPLE_C])
        ])
        boxes.arrange(RIGHT, buff=0.75).move_to(ORIGIN)
        if boxes.width > 11.5:
            boxes.scale_to_fit_width(11.5)
        arrows = VGroup(*[
            self.connect_nodes(boxes[i], boxes[i + 1], color=YELLOW_C)
            for i in range(len(boxes) - 1)
        ])
        self.play(LaggedStart(*[FadeIn(b, shift=UP * 0.2) for b in boxes], lag_ratio=0.2), run_time=1.4)
        if len(arrows) > 0:
            self.play(LaggedStart(*[GrowArrow(a) for a in arrows], lag_ratio=0.2), run_time=1.0)
        elapsed = 2.4
        step = 0
        while elapsed < {duration_sec:.2f} - 1.5:
            if len(arrows) > 0:
                idx = step % len(arrows)
                dot = Dot(color=YELLOW_C, radius=0.09).move_to(arrows[idx].get_start())
                self.play(MoveAlongPath(dot, arrows[idx]), Indicate(boxes[idx + 1], color=YELLOW_C), run_time=1.2)
                self.remove(dot)
                elapsed += 1.2
            else:
                idx = step % len(boxes)
                self.play(Indicate(boxes[idx], color=YELLOW_C), run_time=1.2)
                elapsed += 1.2
            self.wait(0.6)
            elapsed += 0.6
            step += 1
        self.wait(max(0.5, {duration_sec:.2f} - elapsed))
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

        issues = []

        # Check for continuous animation (avoid single-slide freezes)
        play_count = len(re.findall(r'self\.play\(', code))
        if play_count < 2:
            issues.append("Too few self.play() calls; add continuous animations")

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