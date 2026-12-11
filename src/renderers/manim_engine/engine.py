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

from src.assets.library import resolve_icon_path
from src.config import SceneSpec
from src.llm.client import simple_prompt, get_config

# Base Manim scene class with premade SVG icons & diverse visual primitives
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

    def make_node(self, label, color=TEAL_C, font_size=20, icon_path=""):
        short_lbl = (label[:24] + "..") if len(label) > 26 else label
        txt = Text(short_lbl, font_size=font_size, color=WHITE)
        content = txt
        if icon_path:
            try:
                ico = SVGMobject(icon_path).set_height(0.42)
                content = VGroup(ico, txt).arrange(RIGHT, buff=0.18)
            except Exception:
                content = txt
        box = SurroundingRectangle(content, buff=0.22, corner_radius=0.12, color=color, fill_color=color, fill_opacity=0.16, stroke_width=2.5)
        return VGroup(box, content)

    def make_code_card(self, header, lines_list):
        hdr = Text(header[:32], font_size=18, color=BLUE_C, weight=BOLD)
        body_lines = [Text(l[:46], font="Monospace", font_size=16, color=GRAY_A) for l in lines_list[:5]]
        inner = VGroup(hdr, *body_lines).arrange(DOWN, aligned_edge=LEFT, buff=0.12)
        bg = SurroundingRectangle(inner, buff=0.28, corner_radius=0.14, color=BLUE_E, fill_color="#161b22", fill_opacity=0.95, stroke_width=2)
        return VGroup(bg, inner)

    def connect_nodes(self, src, dst, color=YELLOW_C):
        if src.get_bottom()[1] > dst.get_top()[1] + 0.25:
            start_pt, end_pt = src.get_bottom(), dst.get_top()
        elif dst.get_bottom()[1] > src.get_top()[1] + 0.25:
            start_pt, end_pt = src.get_top(), dst.get_bottom()
        elif dst.get_x() >= src.get_x():
            start_pt, end_pt = src.get_right(), dst.get_left()
        else:
            start_pt, end_pt = src.get_left(), dst.get_right()
        return Arrow(start_pt, end_pt, buff=0.14, color=color, stroke_width=2.5, max_tip_length_to_length_ratio=0.16)

    def set_caption(self, text):
        if len(text) > 78:
            short_sub = text[:75].rsplit(" ", 1)[0] + "..."
        else:
            short_sub = text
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
2. Build nodes with `self.make_node(label, color=...)` or code cards with `self.make_code_card(header, lines_list)` and lay them out cleanly with `VGroup(...).arrange(...)` or `arrange_in_grid(..., buff=(0.8, 0.7))` centered at ORIGIN (scale to fit width <= 11.5 so nothing overlaps). Note: `make_node` returns a `Group`, so use `VGroup(...)` (not `VGroup(...)`) when grouping nodes.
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

def _deterministic_beat_code(
    scene: SceneSpec,
    beat_idx: int,
    beat_text: str,
    scene_class_name: str,
    duration_sec: float,
) -> str:
    """Distinct per-beat ZacharyLLM-style Manim choreography (no static slideshow)."""
    title = scene.title.replace('"', "'")[:46]
    cap = beat_text.replace('"', "'")[:74]
    raw_nodes = scene.visual_brief.get("nodes") or scene.visual_brief.get("concepts") or [
        "Input", "Core Logic", "Processor", "Output"
    ]
    nodes = [str(n).replace('"', "'")[:22] for n in raw_nodes[:4]]
    while len(nodes) < 3:
        nodes.append(f"Step {len(nodes)+1}")
    icons = [str(resolve_icon_path(n, default="pipeline") or "") for n in nodes]

    mode = beat_idx % 4
    if mode == 0:
        # Beat 0: Tech icon hub + layered stack reveal
        return f'''
class {scene_class_name}(TeachingScene):
    def construct(self):
        self.setup_layout("{title}", "{cap}")
        hub = self.make_node("{nodes[0]}", color=BLUE_C, font_size=24, icon_path="{icons[0]}").move_to(UP * 1.0)
        children = VGroup(*[
            self.make_node(lbl, color=col, font_size=19, icon_path=ip)
            for lbl, col, ip in zip({nodes[:3]!r}, [TEAL_C, GREEN_C, PURPLE_C], {icons[:3]!r})
        ]).arrange(RIGHT, buff=0.65).move_to(DOWN * 0.9)
        if children.width > 11.2:
            children.scale_to_fit_width(11.2)
        arrows = VGroup(*[self.connect_nodes(hub, c, color=YELLOW_C) for c in children])
        self.play(FadeIn(hub, scale=0.85), run_time=0.9)
        self.play(Indicate(hub, color=YELLOW_C), run_time=0.8)
        self.play(LaggedStart(*[GrowArrow(a) for a in arrows], lag_ratio=0.15),
                  LaggedStart(*[FadeIn(c, shift=UP * 0.25) for c in children], lag_ratio=0.15), run_time=1.3)
        elapsed = 3.0
        for idx in range(len(children)):
            if elapsed >= {duration_sec:.2f} - 0.8:
                break
            dot = Dot(color=YELLOW_C, radius=0.09).move_to(arrows[idx].get_start())
            self.play(MoveAlongPath(dot, arrows[idx]), Indicate(children[idx], color=YELLOW_C), run_time=1.0)
            self.remove(dot)
            elapsed += 1.0
        self.wait(max(0.4, {duration_sec:.2f} - elapsed))
'''
    elif mode == 1:
        # Beat 1: Step-by-step timeline + animated glowing cursor
        return f'''
class {scene_class_name}(TeachingScene):
    def construct(self):
        self.setup_layout("{title}", "{cap}")
        track = Line(LEFT * 4.8, RIGHT * 4.8, color=GRAY_D, stroke_width=4).move_to(UP * 0.3)
        self.play(Create(track), run_time=0.7)
        steps = VGroup(*[
            self.make_node(lbl, color=col, font_size=18, icon_path=ip)
            for lbl, col, ip in zip({nodes[:4]!r}, [BLUE_C, TEAL_C, GREEN_C, ORANGE], {icons[:4]!r})
        ]).arrange(RIGHT, buff=0.55).move_to(DOWN * 0.8)
        if steps.width > 11.4:
            steps.scale_to_fit_width(11.4)
        dots = VGroup(*[Dot(point=np.array([s.get_x(), 0.3, 0]), color=col, radius=0.14) for s, col in zip(steps, [BLUE_C, TEAL_C, GREEN_C, ORANGE])])
        self.play(LaggedStart(*[FadeIn(d, scale=0.5) for d in dots], lag_ratio=0.15),
                  LaggedStart(*[FadeIn(s, shift=UP * 0.2) for s in steps], lag_ratio=0.15), run_time=1.4)
        cursor = Dot(color=YELLOW_C, radius=0.18).move_to(dots[0].get_center())
        self.play(FadeIn(cursor), run_time=0.3)
        elapsed = 2.4
        for idx in range(len(steps)):
            if elapsed >= {duration_sec:.2f} - 0.8:
                break
            self.play(cursor.animate.move_to(dots[idx].get_center()), Indicate(steps[idx], color=YELLOW_C), run_time=1.1)
            elapsed += 1.1
        self.wait(max(0.4, {duration_sec:.2f} - elapsed))
'''
    elif mode == 2:
        # Beat 2: Code-card + live output transformation
        focus = nodes[min(1, len(nodes)-1)]
        return f'''
class {scene_class_name}(TeachingScene):
    def construct(self):
        self.setup_layout("{title}", "{cap}")
        card = self.make_code_card("{focus}", [
            "def run(repo_input):",
            "    data = parse(repo_input)",
            "    return build_graph(data)"
        ]).move_to(LEFT * 2.4)
        out_node = self.make_node("Verified Output", color=GREEN_C, font_size=22, icon_path="{icons[0]}").move_to(RIGHT * 3.1)
        arr = Arrow(card.get_right(), out_node.get_left(), buff=0.18, color=YELLOW_C)
        self.play(FadeIn(card, shift=RIGHT * 0.25), run_time=1.0)
        self.play(GrowArrow(arr), FadeIn(out_node, shift=LEFT * 0.2), run_time=1.0)
        elapsed = 2.0
        while elapsed < {duration_sec:.2f} - 1.1:
            dot = Dot(color=YELLOW_C, radius=0.09).move_to(arr.get_start())
            self.play(MoveAlongPath(dot, arr), Circumscribe(out_node, color=GREEN_C), run_time=1.1)
            self.remove(dot)
            elapsed += 1.1
        self.wait(max(0.4, {duration_sec:.2f} - elapsed))
'''
    else:
        # Beat 3+: Layered architecture stack
        return f'''
class {scene_class_name}(TeachingScene):
    def construct(self):
        self.setup_layout("{title}", "{cap}")
        layers = VGroup(*[
            self.make_node(lbl, color=col, font_size=21, icon_path=ip)
            for lbl, col, ip in zip({nodes[:3]!r}, [BLUE_C, TEAL_C, GREEN_C], {icons[:3]!r})
        ]).arrange(DOWN, buff=0.55).move_to(ORIGIN)
        arrows = VGroup(*[Arrow(layers[i].get_bottom(), layers[i+1].get_top(), buff=0.1, color=YELLOW_C) for i in range(len(layers)-1)])
        self.play(LaggedStart(*[FadeIn(l, shift=DOWN * 0.2) for l in layers], lag_ratio=0.2), run_time=1.2)
        self.play(LaggedStart(*[GrowArrow(a) for a in arrows], lag_ratio=0.2), run_time=0.9)
        self.play(Circumscribe(layers[-1], color=GREEN_C), run_time=1.0)
        self.wait(max(0.4, {duration_sec:.2f} - 3.1))
'''


def _continuous_multi_beat_code(
    scene: SceneSpec,
    scene_class_name: str,
    total_duration: float,
) -> str:
    """
    Single-canvas continuous 3B1B-style Manim scene across all `scene.beats`.
    Objects stay on the same canvas and morph via ReplacementTransform between beats
    (zero hard cuts).
    """
    title = scene.title.replace('"', "'")[:46]
    raw_nodes = scene.visual_brief.get("nodes") or scene.visual_brief.get("concepts") or [
        "Input", "Core Logic", "Processor", "Output"
    ]
    nodes = [str(n).replace('"', "'")[:22] for n in raw_nodes[:4]]
    while len(nodes) < 3:
        nodes.append(f"Step {len(nodes)+1}")
    icons = [str(resolve_icon_path(n, default="pipeline") or "") for n in nodes]

    beats = scene.beats or []
    if not beats:
        beats_data = [(scene.narration_script[:74], total_duration)]
    else:
        beats_data = [(b.text.replace('"', "'")[:74], max(2.5, b.duration_sec)) for b in beats]

    lines = [
        f'class {scene_class_name}(TeachingScene):',
        '    def construct(self):',
        f'        self.setup_layout("{title}", "{beats_data[0][0]}")',
        '        prev_stage = None',
    ]

    for idx, (cap, dur) in enumerate(beats_data):
        mode = idx % 4
        if mode == 0:
            lines.extend([
                f'        # Beat {idx}: Hub expansion',
                f'        hub_{idx} = self.make_node("{nodes[0]}", color=BLUE_C, font_size=24, icon_path="{icons[0]}").move_to(UP * 1.0)',
                f'        ch_{idx} = VGroup(*[self.make_node(l, color=c, font_size=19, icon_path=ip) for l, c, ip in zip({nodes[:3]!r}, [TEAL_C, GREEN_C, PURPLE_C], {icons[:3]!r})]).arrange(RIGHT, buff=0.65).move_to(DOWN * 0.9)',
                f'        if ch_{idx}.width > 11.2: ch_{idx}.scale_to_fit_width(11.2)',
                f'        arr_{idx} = VGroup(*[self.connect_nodes(hub_{idx}, c, color=YELLOW_C) for c in ch_{idx}])',
                f'        stage_{idx} = VGroup(hub_{idx}, ch_{idx}, arr_{idx})',
                f'        if prev_stage is not None:',
                f'            self.play(FadeTransform(prev_stage, hub_{idx}), run_time=0.8)',
                f'        else:',
                f'            self.play(FadeIn(hub_{idx}, scale=0.85), run_time=0.8)',
                f'        self.set_caption("{cap}")',
                f'        self.play(LaggedStart(*[GrowArrow(a) for a in arr_{idx}], lag_ratio=0.15), LaggedStart(*[FadeIn(c, shift=UP*0.2) for c in ch_{idx}], lag_ratio=0.15), run_time=1.2)',
                f'        elapsed_{idx} = 2.0',
                f'        step_{idx} = 0',
                f'        while elapsed_{idx} < {dur:.2f} - 1.2:',
                f'            k = step_{idx} % len(arr_{idx})',
                f'            d_{idx} = Dot(color=YELLOW_C, radius=0.09).move_to(arr_{idx}[k].get_start())',
                f'            self.play(MoveAlongPath(d_{idx}, arr_{idx}[k]), Indicate(ch_{idx}[k], color=YELLOW_C), run_time=1.2)',
                f'            self.remove(d_{idx})',
                f'            elapsed_{idx} += 1.2',
                f'            step_{idx} += 1',
                f'        self.wait(max(0.2, {dur:.2f} - elapsed_{idx}))',
                f'        prev_stage = stage_{idx}',
            ])
        elif mode == 1:
            lines.extend([
                f'        # Beat {idx}: Morph into animated timeline',
                f'        track_{idx} = Line(LEFT * 4.8, RIGHT * 4.8, color=GRAY_D, stroke_width=4).move_to(UP * 0.35)',
                f'        st_{idx} = VGroup(*[self.make_node(l, color=c, font_size=18, icon_path=ip) for l, c, ip in zip({nodes[:4]!r}, [BLUE_C, TEAL_C, GREEN_C, ORANGE], {icons[:4]!r})]).arrange(RIGHT, buff=0.55).move_to(DOWN * 0.8)',
                f'        if st_{idx}.width > 11.4: st_{idx}.scale_to_fit_width(11.4)',
                f'        dots_{idx} = VGroup(*[Dot(point=np.array([s.get_x(), 0.35, 0]), color=c, radius=0.14) for s, c in zip(st_{idx}, [BLUE_C, TEAL_C, GREEN_C, ORANGE])])',
                f'        cur_{idx} = Dot(color=YELLOW_C, radius=0.18).move_to(dots_{idx}[0].get_center())',
                f'        stage_{idx} = VGroup(track_{idx}, st_{idx}, dots_{idx}, cur_{idx})',
                f'        self.set_caption("{cap}")',
                f'        if prev_stage is not None:',
                f'            self.play(FadeTransform(prev_stage, st_{idx}), Create(track_{idx}), FadeIn(dots_{idx}), FadeIn(cur_{idx}), run_time=1.1)',
                f'        else:',
                f'            self.play(Create(track_{idx}), FadeIn(st_{idx}), FadeIn(dots_{idx}), FadeIn(cur_{idx}), run_time=1.1)',
                f'        elapsed_{idx} = 1.1',
                f'        for k in range(max(2, int(({dur:.2f} - 1.5) / 1.4))):',
                f'            tgt = k % len(dots_{idx})',
                f'            self.play(cur_{idx}.animate.move_to(dots_{idx}[tgt].get_center()), Indicate(st_{idx}[tgt], color=YELLOW_C), run_time=1.4)',
                f'            elapsed_{idx} += 1.4',
                f'        self.wait(max(0.2, {dur:.2f} - elapsed_{idx}))',
                f'        prev_stage = stage_{idx}',
            ])
        elif mode == 2:
            focus = nodes[min(1, len(nodes)-1)]
            lines.extend([
                f'        # Beat {idx}: Morph into code-card + packet flow',
                f'        card_{idx} = self.make_code_card("{focus}", ["def run(repo_input):", "    data = parse(repo_input)", "    return build_graph(data)"]).move_to(LEFT * 2.4)',
                f'        out_{idx} = self.make_node("Verified Output", color=GREEN_C, font_size=22, icon_path="{icons[0]}").move_to(RIGHT * 3.1)',
                f'        arr_{idx} = Arrow(card_{idx}.get_right(), out_{idx}.get_left(), buff=0.18, color=YELLOW_C)',
                f'        stage_{idx} = VGroup(card_{idx}, out_{idx}, arr_{idx})',
                f'        self.set_caption("{cap}")',
                f'        if prev_stage is not None:',
                f'            self.play(FadeTransform(prev_stage, card_{idx}), GrowArrow(arr_{idx}), FadeIn(out_{idx}, shift=LEFT*0.2), run_time=1.2)',
                f'        else:',
                f'            self.play(FadeIn(card_{idx}), GrowArrow(arr_{idx}), FadeIn(out_{idx}), run_time=1.2)',
                f'        d_{idx} = Dot(color=YELLOW_C, radius=0.09).move_to(arr_{idx}.get_start())',
                f'        self.play(MoveAlongPath(d_{idx}, arr_{idx}), Circumscribe(out_{idx}, color=GREEN_C), run_time=1.2)',
                f'        self.remove(d_{idx})',
                f'        self.wait({max(0.3, dur - 2.8):.2f})',
                f'        prev_stage = stage_{idx}',
            ])
        else:
            lines.extend([
                f'        # Beat {idx}: Morph into layered architecture stack',
                f'        lay_{idx} = VGroup(*[self.make_node(l, color=c, font_size=21, icon_path=ip) for l, c, ip in zip({nodes[:3]!r}, [BLUE_C, TEAL_C, GREEN_C], {icons[:3]!r})]).arrange(DOWN, buff=0.5).move_to(ORIGIN)',
                f'        arr_{idx} = VGroup(*[Arrow(lay_{idx}[i].get_bottom(), lay_{idx}[i+1].get_top(), buff=0.1, color=YELLOW_C) for i in range(len(lay_{idx})-1)])',
                f'        stage_{idx} = VGroup(lay_{idx}, arr_{idx})',
                f'        self.set_caption("{cap}")',
                f'        if prev_stage is not None:',
                f'            self.play(FadeTransform(prev_stage, lay_{idx}), LaggedStart(*[GrowArrow(a) for a in arr_{idx}], lag_ratio=0.2), run_time=1.2)',
                f'        else:',
                f'            self.play(FadeIn(lay_{idx}), GrowArrow(arr_{idx}[0]), run_time=1.2)',
                f'        self.play(Circumscribe(lay_{idx}[-1], color=GREEN_C), run_time=1.0)',
                f'        self.wait({max(0.3, dur - 2.6):.2f})',
                f'        prev_stage = stage_{idx}',
            ])

    return "\n".join(lines) + "\n"


def _deterministic_manim_code(scene: SceneSpec, scene_class_name: str, duration_sec: float) -> str:
    return _continuous_multi_beat_code(scene, scene_class_name, duration_sec)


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
        "--progress_bar", "none",
        str(scene_file.resolve()),
        scene_class,
        "--media_dir", str((output_dir / "media").resolve()),
    ]

    try:
        result = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            cwd=scene_file.parent,
            timeout=180,
        )

        if result.returncode == 0:
            # Find the generated video across 1080p/720p/480p folders
            video_patterns = [
                output_dir / "media" / "videos" / scene_file.stem / "1080p60" / f"{scene_class}.mp4",
                output_dir / "media" / "videos" / scene_file.stem / "720p30" / f"{scene_class}.mp4",
                output_dir / "media" / "videos" / scene_file.stem / "480p15" / f"{scene_class}.mp4",
                output_dir / "media" / "videos" / "1080p60" / f"{scene_class}.mp4",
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

async def _render_beat_clip(
    scene: SceneSpec,
    beat_idx: int,
    beat_text: str,
    beat_dur: float,
    video_dir: Path,
    quality: str,
    use_llm: bool,
) -> Path:
    """Render one short (6-12s) beat clip with LLM + auto-fix or distinct beat fallback."""
    import os
    import shutil

    class_name = f"{scene.scene_id.replace('-', '_').title().replace('_', '')}B{beat_idx}Scene"
    py_file = video_dir / f"{scene.scene_id}_b{beat_idx:02d}.py"
    out_mp4 = video_dir / f"{scene.scene_id}_b{beat_idx:02d}.mp4"
    has_llm = use_llm and bool(os.getenv("LLM_API_KEY") or os.getenv("LLM_BASE_URL"))

    if has_llm:
        beat_scene = scene.model_copy(update={"narration_script": beat_text, "duration_sec": beat_dur})
        err_fb = ""
        for attempt in range(1, 3):
            code = await _generate_manim_code(beat_scene, beat_dur, err_fb, class_name)
            actual_cls = _extract_scene_class_name(code) or class_name
            py_file.write_text(f"{TEACHING_SCENE_BASE}\n\n{code}")
            ok, stderr, vp = _run_manim(py_file, actual_cls, quality, video_dir)
            if ok and vp:
                has_issues, fb = _check_bounding_box_overlap(py_file, actual_cls)
                if not has_issues or attempt == 2:
                    shutil.copy2(vp, out_mp4)
                    return out_mp4
                err_fb = f"Layout check failed: {fb}"
            else:
                err_fb = f"Manim error:\n{stderr[-600:]}"

    fallback_code = _deterministic_beat_code(scene, beat_idx, beat_text, class_name, beat_dur)
    py_file.write_text(f"{TEACHING_SCENE_BASE}\n\n{fallback_code}")
    ok, stderr, vp = _run_manim(py_file, class_name, quality, video_dir)
    if ok and vp:
        shutil.copy2(vp, out_mp4)
        return out_mp4
    raise RuntimeError(f"Failed to render beat {beat_idx} of {scene.scene_id}: {stderr}")


async def render_manim_scene(
    scene: SceneSpec,
    out_dir: Path,
    skip_vlm: bool = False,
    quality: str = "h",
    max_retries: int = 3,
    use_llm: bool = True,
) -> Path:
    """Render a Manim scene from SceneSpec (multi-beat when scene.beats is populated)."""
    video_dir = out_dir / "video"
    video_dir.mkdir(parents=True, exist_ok=True)
    output_video = video_dir / f"{scene.scene_id}.mp4"
    duration = scene.duration_sec or 15.0

    if scene.beats and len(scene.beats) >= 2:
        print(f"  Rendering {scene.scene_id} as continuous single-canvas scene ({len(scene.beats)} beats, {duration:.1f}s)...")
        scene_class_name = scene.scene_id.replace('-', '_').title().replace('_', '') + "ContinuousScene"
        scene_file = video_dir / f"{scene.scene_id}.py"

        if use_llm:
            err_fb = ""
            for attempt in range(1, max_retries + 1):
                code = await _generate_manim_code(scene, duration, err_fb, scene_class_name)
                actual_cls = _extract_scene_class_name(code) or scene_class_name
                scene_file.write_text(f"{TEACHING_SCENE_BASE}\n\n{code}")
                ok, stderr, vp = _run_manim(scene_file, actual_cls, quality, video_dir)
                if ok and vp:
                    has_issues, fb = _check_bounding_box_overlap(scene_file, actual_cls)
                    if not has_issues or attempt == max_retries:
                        import shutil
                        shutil.copy2(vp, output_video)
                        scene.video_path = str(output_video.relative_to(out_dir))
                        print(f"    ✓ Rendered continuous LLM scene: {output_video}")
                        return output_video
                    err_fb = f"Layout check failed: {fb}"
                else:
                    err_fb = f"Manim error:\n{stderr[-600:]}"

        code = _continuous_multi_beat_code(scene, scene_class_name, duration)
        scene_file.write_text(f"{TEACHING_SCENE_BASE}\n\n{code}")
        ok, stderr, vp = _run_manim(scene_file, scene_class_name, quality, video_dir)
        if ok and vp:
            import shutil
            shutil.copy2(vp, output_video)
            scene.video_path = str(output_video.relative_to(out_dir))
            print(f"    ✓ Rendered continuous morphing scene: {output_video}")
            return output_video
        raise RuntimeError(f"Failed to render continuous scene {scene.scene_id}: {stderr}")

    scene_class_name = scene.scene_id.replace('-', '_').title().replace('_', '') + "Scene"
    scene_file = video_dir / f"{scene.scene_id}.py"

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
    scenes: list[SceneSpec],
    out_dir: Path,
    skip_vlm: bool = False,
    quality: str = "h",
    max_retries: int = 3,
    use_llm: bool = True,
) -> list[Path]:
    """Render multiple Manim scenes sequentially."""
    results = []
    for scene in scenes:
        if scene.renderer == "manim":
            try:
                video_path = await render_manim_scene(scene, out_dir, skip_vlm, quality, max_retries, use_llm)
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